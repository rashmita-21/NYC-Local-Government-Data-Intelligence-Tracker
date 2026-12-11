"""Politely probe candidate NYC official government URLs and check robots.txt."""

import csv
import time
import urllib.robotparser
from urllib.parse import urlparse, urljoin
import requests
from bs4 import BeautifulSoup

USER_AGENT = "NYC-Gov-Data-Intelligence-Tracker/1.0 (+public-interest-research; polite-2.5s-delay)"
CANDIDATES = [
    ("cpc_meetings", "NYC Department of City Planning", "City Planning Commission Meetings & Dispositions", "https://www.nyc.gov/site/planning/about/commission-meetings.page", "commission_meetings"),
    ("cpc_calendar", "NYC Department of City Planning", "City Planning Commission Calendar", "https://www.nyc.gov/site/planning/about/calendar.page", "calendar"),
    ("cpc_participate", "NYC Department of City Planning", "City Planning Commission Participate & Comment", "https://www.nyc.gov/content/planning/pages/commission/participate-and-comment", "commission_agenda"),
    ("bsa_hearings", "NYC Board of Standards and Appeals", "BSA Public Hearings", "https://www.nyc.gov/site/bsa/public-hearings/public-hearings.page", "public_hearings"),
    ("bsa_upcoming", "NYC Board of Standards and Appeals", "BSA Upcoming Hearings", "https://www.nyc.gov/site/bsa/public-hearings/upcoming-hearings.page", "upcoming_hearings"),
    ("dcas_city_record", "NYC DCAS", "DCAS The City Record", "https://www.nyc.gov/site/dcas/about/city-record.page", "official_journal"),
    ("crol_portal", "NYC DCAS", "The City Record Online (CROL)", "https://a856-cityrecord.nyc.gov/", "portal"),
    ("dcp_zap_download", "NYC Department of City Planning", "DCP ZAP Open Data Download Page", "https://www.nyc.gov/site/planning/data-maps/open-data/dwn-zap.page", "open_data"),
    ("dcp_pluto_download", "NYC Department of City Planning", "DCP PLUTO Open Data Download Page", "https://www.nyc.gov/site/planning/data-maps/open-data/dwn-pluto-mappluto.page", "open_data"),
    ("lpc_hearings", "NYC Landmarks Preservation Commission", "LPC Public Hearings and Meetings", "https://www.nyc.gov/site/lpc/hearings/hearings.page", "public_hearings"),
    ("bk_cb1", "Brooklyn Community Board 1", "Brooklyn Community Board 1", "https://www.nyc.gov/site/brooklyncb1/index.page", "community_board"),
    ("qn_cb1", "Queens Community Board 1", "Queens Community Board 1", "https://www.nyc.gov/site/queenscb1/index.page", "community_board"),
]

DOC_EXTS = (".pdf", ".csv", ".xlsx", ".xls", ".zip", ".doc", ".docx")

def check_robots(base_url, target_url, session):
    parsed = urlparse(base_url)
    robots_url = f"{parsed.scheme}://{parsed.netloc}/robots.txt"
    rp = urllib.robotparser.RobotFileParser()
    try:
        r = session.get(robots_url, timeout=15)
        if r.status_code == 200:
            rp.parse(r.text.splitlines())
            allowed = rp.can_fetch(USER_AGENT, target_url)
            return r.status_code, allowed, robots_url
        elif r.status_code in (403, 401):
            return r.status_code, False, robots_url
        else:
            # 404 on robots.txt -> allowed per RFC 9309
            return r.status_code, True, robots_url
    except Exception as exc:
        return f"ERR:{type(exc).__name__}", True, robots_url

def main():
    session = requests.Session()
    session.headers.update({"User-Agent": USER_AGENT})
    robots_cache = {}
    results = []

    for idx, (sid, agency, name, url, stype) in enumerate(CANDIDATES):
        parsed = urlparse(url)
        host = f"{parsed.scheme}://{parsed.netloc}"
        if host not in robots_cache:
            rp = urllib.robotparser.RobotFileParser()
            r_url = f"{host}/robots.txt"
            try:
                r_rob = session.get(r_url, timeout=15)
                if r_rob.status_code == 200:
                    rp.parse(r_rob.text.splitlines())
                    robots_cache[host] = ("parsed", rp)
                elif r_rob.status_code in (401, 403):
                    robots_cache[host] = ("blocked", None)
                else:
                    robots_cache[host] = ("allow_all", None)
            except Exception:
                robots_cache[host] = ("allow_all", None)
            time.sleep(2.5)

        mode, rp_obj = robots_cache[host]
        if mode == "blocked":
            allowed = False
        elif mode == "parsed":
            allowed = rp_obj.can_fetch(USER_AGENT, url)
        else:
            allowed = True

        time.sleep(2.5)

        if not allowed:
            results.append((sid, agency, name, url, "BLOCKED_BY_ROBOTS", "", 0, 0, "no", "robots.txt disallows"))
            print(f"[{sid}] BLOCKED by robots.txt")
            continue

        try:
            resp = session.get(url, timeout=20, allow_redirects=True)
            html = resp.text if "html" in resp.headers.get("Content-Type", "").lower() else ""
            soup = BeautifulSoup(html, "html.parser") if html else None
            links = soup.find_all("a", href=True) if soup else []
            doc_links = []
            for a in links:
                href = urljoin(resp.url, a["href"].strip())
                low = href.lower().split("?")[0]
                if any(low.endswith(ext) for ext in DOC_EXTS) or ".pdf" in href.lower():
                    doc_links.append(href)
            text_len = len(soup.get_text(" ", strip=True)) if soup else 0
            js_hint = ""
            if soup and text_len < 300 and len(soup.find_all("script")) > 0:
                js_hint = "possible_js_shell"
            verified = "yes" if resp.status_code == 200 else "no"
            results.append((sid, agency, name, url, resp.status_code, resp.url, len(links), len(doc_links), verified, js_hint))
            print(f"[{sid}] status={resp.status_code} final={resp.url} links={len(links)} docs={len(doc_links)} text_len={text_len} {js_hint}")
            if doc_links:
                for dl in doc_links[:5]:
                    print(f"    sample_doc: {dl}")
        except Exception as exc:
            results.append((sid, agency, name, url, f"ERR:{type(exc).__name__}", "", 0, 0, "no", str(exc)[:120]))
            print(f"[{sid}] ERROR: {exc}")

    with open("outputs/source_probe.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["id", "agency", "name", "url", "http_status", "final_url", "total_links", "doc_links", "verified", "notes"])
        w.writerows(results)

if __name__ == "__main__":
    main()
