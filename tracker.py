"""Local Government Data Intelligence Tracker (NYC).

Polite, robots.txt-compliant change-detection, document-cataloging, and
link-verification tracker for official NYC government pages listed in sources.csv.
"""

import argparse
import csv
import hashlib
import json
import os
import re
import sqlite3
import time
import urllib.robotparser
from datetime import datetime, timezone
from urllib.parse import urljoin, urlparse

import requests
from bs4 import BeautifulSoup

USER_AGENT = "NYC-Gov-Data-Intelligence-Tracker/1.1 (+public-interest-research; polite-2.5s-delay)"
REQUEST_DELAY_SEC = 2.5
DB_PATH = "tracker.db"
SOURCES_PATH = "sources.csv"
RETIRED_SOURCES_PATH = "retired_sources.csv"
OUTPUTS_DIR = "outputs"
PDF_DOWNLOAD_DIR = "downloaded_pdfs"

DOC_EXTS = (".pdf", ".csv", ".xlsx", ".xls", ".zip", ".doc", ".docx")

MONTH_MAP = {
    "january": 1, "jan": 1,
    "february": 2, "feb": 2,
    "march": 3, "mar": 3,
    "april": 4, "apr": 4,
    "may": 5,
    "june": 6, "jun": 6,
    "july": 7, "jul": 7,
    "august": 8, "aug": 8,
    "september": 9, "sep": 9, "sept": 9,
    "october": 10, "oct": 10,
    "november": 11, "nov": 11,
    "december": 12, "dec": 12,
}

# Ordered from highest precision (day) to lowest (year)
DAY_PATTERNS = [
    # YYYY-MM-DD or YYYY_MM_DD
    (re.compile(r"(?<!\d)(20\d{2})[-_](0?[1-9]|1[0-2])[-_](0?[1-9]|[12]\d|3[01])(?!\d)"), "ymd"),
    # Month Day(s), Year (e.g. "December 14th, 2026" or "december_14_15_2026")
    (re.compile(r"\b(january|february|march|april|may|june|july|august|september|october|november|december|jan|feb|mar|apr|jun|jul|aug|sep|sept|oct|nov|dec)\.?\s+(\d{1,2})(?:st|nd|rd|th)?(?:\s*[-&/]\s*\d{1,2}(?:st|nd|rd|th)?)?,?\s+(20\d{2})\b", re.IGNORECASE), "month_day_year"),
    (re.compile(r"(january|february|march|april|may|june|july|august|september|october|november|december)[_-](\d{1,2})(?:[_-](\d{1,2}))?[_-](20\d{2})(?!\d)", re.IGNORECASE), "month_day_year_slug"),
    # MM-DD-YYYY or MM_DD_YYYY
    (re.compile(r"(?<!\d)(0?[1-9]|1[0-2])[-_](0?[1-9]|[12]\d|3[01])[-_](20\d{2})(?!\d)"), "mdy4"),
    # MM-DD-YY or MM_DD_YY (2000-2029)
    (re.compile(r"(?<!\d)(0?[1-9]|1[0-2])[-_](0?[1-9]|[12]\d|3[01])[-_]([0-2]\d)(?!\d)"), "mdy2"),
    # MMDDYYYY (e.g. 09152022)
    (re.compile(r"(?<!\d)(0[1-9]|1[0-2])(0[1-9]|[12]\d|3[01])(20\d{2})(?!\d)"), "mmddyyyy"),
    # YYMMDD with lookarounds (e.g. adminnotice_260623_re_...)
    (re.compile(r"(?<!\d)(2\d)(0[1-9]|1[0-2])(0[1-9]|[12]\d|3[01])(?!\d)"), "yymmdd"),
    # YYYYMMDD with lookarounds
    (re.compile(r"(?<!\d)(20\d{2})(0[1-9]|1[0-2])(0[1-9]|[12]\d|3[01])(?!\d)"), "yyyymmdd"),
]

MONTH_PATTERN = re.compile(
    r"\b(january|february|march|april|may|june|july|august|september|october|november|december|jan|feb|mar|apr|jun|jul|aug|sep|sept|oct|nov|dec)\.?\s+(20\d{2})\b",
    re.IGNORECASE,
)
YEAR_PATTERN = re.compile(r"(?<!\d)(20[1-3]\d)(?!\d)")


def is_official_domain(url: str) -> str:
    host = (urlparse(url).hostname or "").lower()
    if host == "nyc.gov" or host.endswith(".nyc.gov") or host == "cityofnewyork.us" or host.endswith(".cityofnewyork.us"):
        return "yes"
    return "no"


def extract_doc_date(text: str, url: str) -> tuple[str, str]:
    """Return (iso_date_or_empty, date_precision: day|month|year|none).

    Year-only filenames return ("", "year") rather than fabricating YYYY-01-01.
    """
    # Check title first, then URL path/filename (avoid matching query params if any)
    url_path = urlparse(url).path
    for candidate in (text or "", url_path or "", f"{text or ''} {url_path or ''}"):
        for regex, kind in DAY_PATTERNS:
            m = regex.search(candidate)
            if not m:
                continue
            try:
                if kind in ("ymd", "yyyymmdd"):
                    y, mo, d = int(m.group(1)), int(m.group(2)), int(m.group(3))
                elif kind == "month_day_year":
                    mo = MONTH_MAP[m.group(1).lower().rstrip(".")]
                    d = int(m.group(2))
                    y = int(m.group(3))
                elif kind == "month_day_year_slug":
                    mo = MONTH_MAP[m.group(1).lower()]
                    d = int(m.group(2))
                    y = int(m.group(4))
                elif kind in ("mdy4", "mmddyyyy"):
                    mo, d, y = int(m.group(1)), int(m.group(2)), int(m.group(3))
                elif kind == "mdy2":
                    mo, d, y = int(m.group(1)), int(m.group(2)), 2000 + int(m.group(3))
                elif kind == "yymmdd":
                    y, mo, d = 2000 + int(m.group(1)), int(m.group(2)), int(m.group(3))
                else:
                    continue
                return datetime(y, mo, d).strftime("%Y-%m-%d"), "day"
            except ValueError:
                continue

    for candidate in (text or "", url_path or ""):
        m_mo = MONTH_PATTERN.search(candidate)
        if m_mo:
            mo = MONTH_MAP[m_mo.group(1).lower().rstrip(".")]
            y = int(m_mo.group(2))
            return f"{y:04d}-{mo:02d}", "month"

    for candidate in (text or "", url_path or ""):
        if YEAR_PATTERN.search(candidate):
            return "", "year"

    return "", "none"


def init_db(conn: sqlite3.Connection) -> None:
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS runs (
            run_id INTEGER PRIMARY KEY AUTOINCREMENT,
            started_at TEXT NOT NULL,
            finished_at TEXT,
            sources_checked INTEGER DEFAULT 0,
            docs_found INTEGER DEFAULT 0,
            changes_detected INTEGER DEFAULT 0
        );
        CREATE TABLE IF NOT EXISTS source_snapshots (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            run_id INTEGER NOT NULL,
            source_id TEXT NOT NULL,
            url TEXT NOT NULL,
            final_url TEXT,
            http_status TEXT,
            official_domain TEXT,
            verified TEXT,
            content_sha256 TEXT,
            text_length INTEGER,
            total_links INTEGER,
            doc_links_count INTEGER,
            newest_doc_date TEXT,
            is_js_only INTEGER DEFAULT 0,
            status_note TEXT,
            checked_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS documents (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            source_id TEXT NOT NULL,
            doc_url TEXT NOT NULL,
            doc_title TEXT,
            doc_type TEXT,
            doc_date TEXT,
            date_precision TEXT DEFAULT 'none',
            first_seen_run INTEGER NOT NULL,
            last_seen_run INTEGER NOT NULL,
            UNIQUE(source_id, doc_url)
        );
        CREATE TABLE IF NOT EXISTS change_events (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            run_id INTEGER NOT NULL,
            source_id TEXT NOT NULL,
            change_type TEXT NOT NULL,
            details TEXT,
            detected_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS link_checks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            run_id INTEGER NOT NULL,
            source_id TEXT NOT NULL,
            doc_url TEXT NOT NULL,
            method_used TEXT,
            http_status TEXT,
            is_broken INTEGER DEFAULT 0,
            checked_at TEXT NOT NULL
        );
    """)
    cols = [r[1] for r in conn.execute("PRAGMA table_info(documents)").fetchall()]
    if "date_precision" not in cols:
        conn.execute("ALTER TABLE documents ADD COLUMN date_precision TEXT DEFAULT 'none'")
    conn.commit()


def check_robots(session: requests.Session, host: str, target_url: str, cache: dict) -> tuple[bool, str]:
    if host not in cache:
        robots_url = f"{host}/robots.txt"
        rp = urllib.robotparser.RobotFileParser()
        try:
            r = session.get(robots_url, timeout=15)
            if r.status_code == 200:
                rp.parse(r.text.splitlines())
                cache[host] = ("parsed", rp)
            elif r.status_code in (401, 403):
                cache[host] = ("blocked", None)
            else:
                cache[host] = ("allow_all", None)
        except Exception:
            cache[host] = ("allow_all", None)
        time.sleep(REQUEST_DELAY_SEC)

    mode, rp = cache[host]
    if mode == "blocked":
        return False, "robots_txt_401_403"
    if mode == "parsed":
        allowed = rp.can_fetch(USER_AGENT, target_url)
        return allowed, "allowed" if allowed else "disallowed_by_robots_txt"
    return True, "no_robots_restriction"


def verify_doc_link(session: requests.Session, url: str, robots_cache: dict) -> tuple[str, str, int]:
    """HEAD check with GET fallback. Return (method_used, status_str, is_broken)."""
    parsed = urlparse(url)
    host = f"{parsed.scheme}://{parsed.netloc}"
    allowed, rnote = check_robots(session, host, url, robots_cache)
    if not allowed:
        return "ROBOTS", rnote, 0

    time.sleep(REQUEST_DELAY_SEC)
    try:
        r = session.head(url, timeout=20, allow_redirects=True)
        if r.status_code == 200:
            return "HEAD", "200", 0
        if r.status_code in (403, 405, 501):
            time.sleep(REQUEST_DELAY_SEC)
            r2 = session.get(url, timeout=20, stream=True, allow_redirects=True)
            st = str(r2.status_code)
            r2.close()
            return "GET_FALLBACK", st, 0 if r2.status_code == 200 else 1
        return "HEAD", str(r.status_code), 1
    except Exception as exc:
        return "HEAD", f"ERR:{type(exc).__name__}", 1


def extract_links_from_json_feed(feed_data, base_url: str) -> tuple[str, list[dict]]:
    """Extract document links from DCP calendar.json feed."""
    doc_links = []
    seen = set()
    if isinstance(feed_data, list):
        for item in feed_data:
            if not isinstance(item, dict):
                continue
            for key in ("calendarLink", "agendaLink", "dispo", "link"):
                raw = (item.get(key) or "").strip()
                if not raw:
                    continue
                abs_url = urljoin(base_url, raw)
                clean_path = abs_url.lower().split("?")[0]
                if any(clean_path.endswith(ext) for ext in DOC_EXTS):
                    if abs_url in seen:
                        continue
                    seen.add(abs_url)
                    title = f"{item.get('title', '')} {item.get('date', '')}".strip() or os.path.basename(clean_path)
                    ext = os.path.splitext(clean_path)[1].lstrip(".").upper()
                    ddate, dprec = extract_doc_date(title, abs_url)
                    doc_links.append({
                        "url": abs_url,
                        "title": title[:250],
                        "doc_type": ext,
                        "doc_date": ddate,
                        "date_precision": dprec,
                    })
    hash_input = json.dumps(feed_data, sort_keys=True)
    return hash_input, doc_links


def run_tracker(mode: str = "daily", check_doc_links: bool = True, download_pdfs: bool = True) -> dict:
    os.makedirs(OUTPUTS_DIR, exist_ok=True)
    os.makedirs(PDF_DOWNLOAD_DIR, exist_ok=True)

    with open(SOURCES_PATH, newline="", encoding="utf-8") as f:
        sources = list(csv.DictReader(f))

    retired_sources = []
    if os.path.exists(RETIRED_SOURCES_PATH):
        with open(RETIRED_SOURCES_PATH, newline="", encoding="utf-8") as f:
            retired_sources = list(csv.DictReader(f))

    conn = sqlite3.connect(DB_PATH)
    init_db(conn)
    started_at = datetime.now(timezone.utc).isoformat()
    cur = conn.cursor()
    cur.execute("INSERT INTO runs (started_at) VALUES (?)", (started_at,))
    run_id = cur.lastrowid
    conn.commit()

    session = requests.Session()
    session.headers.update({"User-Agent": USER_AGENT})
    robots_cache = {}
    changes_detected = 0
    total_docs_seen_this_run = 0
    source_rows_for_export = []
    catalog_rows = []
    tracker_flags = []
    link_check_rows = []

    # Check retired sources once to confirm STALE_SOURCE_URL status separately
    retired_status_rows = []
    for rsrc in retired_sources:
        rsid = rsrc["id"].strip()
        rurl = rsrc["url"].strip()
        parsed = urlparse(rurl)
        host = f"{parsed.scheme}://{parsed.netloc}"
        allowed, _ = check_robots(session, host, rurl, robots_cache)
        time.sleep(REQUEST_DELAY_SEC)
        if not allowed:
            r_status = "BLOCKED_ROBOTS"
        else:
            try:
                resp_r = session.get(rurl, timeout=15, allow_redirects=True)
                r_status = str(resp_r.status_code)
            except Exception as exc:
                r_status = f"ERR:{type(exc).__name__}"
        retired_status_rows.append({
            "id": rsid,
            "agency": rsrc["agency"].strip(),
            "url": rurl,
            "http_status": r_status,
            "flag_type": "STALE_SOURCE_URL" if r_status != "200" else "RETIRED_NOW_200",
            "replacement_url": rsrc.get("replacement_url", "").strip(),
        })
        if r_status != "200":
            tracker_flags.append({
                "flag_id": f"TRK-{rsid}-STALE",
                "source_or_dataset": rsid,
                "severity": "medium",
                "flag_type": "STALE_SOURCE_URL",
                "details": f"Retired source URL returned HTTP {r_status}: {rurl} (replacement: {rsrc.get('replacement_url', '').strip()})",
            })

    for src in sources:
        sid = src["id"].strip()
        agency = src["agency"].strip()
        name = src["name"].strip()
        url = src["url"].strip()
        stype = src.get("source_type", "").strip()
        verified = src["verified"].strip().lower()
        official = is_official_domain(url)
        parsed = urlparse(url)
        host = f"{parsed.scheme}://{parsed.netloc}"

        allowed, robots_note = check_robots(session, host, url, robots_cache)
        time.sleep(REQUEST_DELAY_SEC)

        checked_at = datetime.now(timezone.utc).isoformat()
        if not allowed:
            http_status = "BLOCKED_ROBOTS"
            final_url = url
            content_hash = ""
            text_len = 0
            total_links = 0
            doc_links = []
            newest_doc_date = ""
            is_js_only = 0
            status_note = robots_note
            tracker_flags.append({
                "flag_id": f"TRK-{sid}-ROBOTS",
                "source_or_dataset": sid,
                "severity": "medium",
                "flag_type": "ROBOTS_DISALLOWED",
                "details": f"robots.txt disallowed fetching {url}",
            })
        else:
            try:
                resp = session.get(url, timeout=20, allow_redirects=True)
                http_status = str(resp.status_code)
                final_url = resp.url
                if resp.status_code != 200:
                    content_hash = hashlib.sha256(resp.text.encode("utf-8", errors="replace")).hexdigest()
                    text_len = len(resp.text)
                    total_links = 0
                    doc_links = []
                    newest_doc_date = ""
                    is_js_only = 0
                    status_note = f"HTTP_{resp.status_code}"
                    tracker_flags.append({
                        "flag_id": f"TRK-{sid}-HTTP{resp.status_code}",
                        "source_or_dataset": sid,
                        "severity": "high",
                        "flag_type": "STALE_SOURCE_URL" if resp.status_code == 404 else f"HTTP_{resp.status_code}",
                        "details": f"Active source URL returned HTTP {resp.status_code}: {url}",
                    })
                elif stype == "calendar_api" or final_url.lower().endswith(".json"):
                    feed_data = resp.json()
                    hash_input, doc_links = extract_links_from_json_feed(feed_data, final_url)
                    content_hash = hashlib.sha256(hash_input.encode("utf-8", errors="replace")).hexdigest()
                    text_len = len(resp.text)
                    total_links = len(doc_links)
                    real_dates = [d["doc_date"] for d in doc_links if d["date_precision"] in ("day", "month") and d["doc_date"]]
                    newest_doc_date = max(real_dates) if real_dates else ""
                    is_js_only = 0
                    status_note = "OK_JSON_FEED"
                else:
                    soup = BeautifulSoup(resp.text, "html.parser")
                    visible_text = soup.get_text(" ", strip=True)
                    text_len = len(visible_text)
                    a_tags = soup.find_all("a", href=True)
                    total_links = len(a_tags)

                    scripts_src = " ".join((sc.get("src") or "") for sc in soup.find_all("script"))
                    is_content_loader = "content-loader.js" in scripts_src
                    main_tag = soup.find("main")
                    main_text_len = len(main_tag.get_text(" ", strip=True)) if main_tag else text_len

                    doc_links = []
                    seen_doc_urls = set()
                    for a in a_tags:
                        raw_href = a["href"].strip()
                        abs_url = urljoin(final_url, raw_href)
                        clean_path = abs_url.lower().split("?")[0]
                        if any(clean_path.endswith(ext) for ext in DOC_EXTS):
                            if abs_url in seen_doc_urls:
                                continue
                            seen_doc_urls.add(abs_url)
                            title = a.get_text(" ", strip=True) or os.path.basename(clean_path)
                            ext = os.path.splitext(clean_path)[1].lstrip(".").upper()
                            ddate, dprec = extract_doc_date(title, abs_url)
                            doc_links.append({
                                "url": abs_url,
                                "title": title[:250],
                                "doc_type": ext,
                                "doc_date": ddate,
                                "date_precision": dprec,
                            })

                    real_dates = [d["doc_date"] for d in doc_links if d["date_precision"] in ("day", "month") and d["doc_date"]]
                    newest_doc_date = max(real_dates) if real_dates else ""

                    hash_input = visible_text + "\n" + "\n".join(sorted(d["url"] for d in doc_links))
                    content_hash = hashlib.sha256(hash_input.encode("utf-8", errors="replace")).hexdigest()

                    if total_links == 0 or (is_content_loader and main_text_len == 0 and len(doc_links) == 0):
                        is_js_only = 1
                        status_note = "JS_ONLY_DYNAMIC_CONTENT"
                        tracker_flags.append({
                            "flag_id": f"TRK-{sid}-JSONLY",
                            "source_or_dataset": sid,
                            "severity": "high",
                            "flag_type": "JS_ONLY_SOURCE",
                            "details": f"HTTP 200 returned shell with {total_links} links and 0 doc links (client-side JS rendering): {url}",
                        })
                    else:
                        is_js_only = 0
                        status_note = "OK"

            except Exception as exc:
                http_status = f"ERR:{type(exc).__name__}"
                final_url = url
                content_hash = ""
                text_len = 0
                total_links = 0
                doc_links = []
                newest_doc_date = ""
                is_js_only = 0
                status_note = str(exc)[:180]
                tracker_flags.append({
                    "flag_id": f"TRK-{sid}-ERR",
                    "source_or_dataset": sid,
                    "severity": "high",
                    "flag_type": "REQUEST_ERROR",
                    "details": f"{type(exc).__name__}: {str(exc)[:150]}",
                })

        # Check up to 25 document links on live sources (HEAD, then GET fallback)
        if check_doc_links and http_status == "200" and doc_links:
            for d in doc_links[:25]:
                method_used, l_status, is_broken = verify_doc_link(session, d["url"], robots_cache)
                l_ts = datetime.now(timezone.utc).isoformat()
                cur.execute(
                    """INSERT INTO link_checks (run_id, source_id, doc_url, method_used, http_status, is_broken, checked_at)
                       VALUES (?, ?, ?, ?, ?, ?, ?)""",
                    (run_id, sid, d["url"], method_used, l_status, is_broken, l_ts),
                )
                link_check_rows.append({
                    "source_id": sid,
                    "doc_url": d["url"],
                    "method_used": method_used,
                    "http_status": l_status,
                    "is_broken": is_broken,
                    "checked_at": l_ts,
                })
                if is_broken:
                    tracker_flags.append({
                        "flag_id": f"TRK-{sid}-BROKENLINK-{len(link_check_rows)}",
                        "source_or_dataset": sid,
                        "severity": "high",
                        "flag_type": "BROKEN_DOCUMENT_LINK",
                        "details": f"Document link on live page returned {l_status} via {method_used}: {d['url']}",
                    })

        # Compare against previous snapshot for change detection
        prev = cur.execute(
            """SELECT http_status, content_sha256, doc_links_count
               FROM source_snapshots
               WHERE source_id = ? AND run_id < ?
               ORDER BY run_id DESC LIMIT 1""",
            (sid, run_id),
        ).fetchone()

        if prev is None:
            change_status = "BASELINE_RECORDED"
            cur.execute(
                "INSERT INTO change_events (run_id, source_id, change_type, details, detected_at) VALUES (?, ?, ?, ?, ?)",
                (run_id, sid, "BASELINE_RECORDED", f"status={http_status}, docs={len(doc_links)}", checked_at),
            )
        else:
            prev_status, prev_hash, prev_docs = prev
            diffs = []
            if prev_status != http_status:
                diffs.append(f"http_status:{prev_status}->{http_status}")
            if prev_hash != content_hash:
                diffs.append("content_sha256_changed")
            if prev_docs != len(doc_links):
                diffs.append(f"doc_count:{prev_docs}->{len(doc_links)}")
            if diffs:
                change_status = "CHANGED:" + ";".join(diffs)
                changes_detected += 1
                cur.execute(
                    "INSERT INTO change_events (run_id, source_id, change_type, details, detected_at) VALUES (?, ?, ?, ?, ?)",
                    (run_id, sid, "CHANGED", ";".join(diffs), checked_at),
                )
            else:
                change_status = "UNCHANGED"

        cur.execute(
            """INSERT INTO source_snapshots
               (run_id, source_id, url, final_url, http_status, official_domain, verified,
                content_sha256, text_length, total_links, doc_links_count, newest_doc_date,
                is_js_only, status_note, checked_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                run_id, sid, url, final_url, http_status, official, verified,
                content_hash, text_len, total_links, len(doc_links), newest_doc_date,
                is_js_only, status_note, checked_at,
            ),
        )

        dated_docs_count = sum(1 for d in doc_links if d["date_precision"] in ("day", "month"))

        for d in doc_links:
            total_docs_seen_this_run += 1
            existing = cur.execute(
                "SELECT id FROM documents WHERE source_id = ? AND doc_url = ?",
                (sid, d["url"]),
            ).fetchone()
            if existing is None:
                cur.execute(
                    """INSERT INTO documents (source_id, doc_url, doc_title, doc_type, doc_date, date_precision, first_seen_run, last_seen_run)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                    (sid, d["url"], d["title"], d["doc_type"], d["doc_date"], d["date_precision"], run_id, run_id),
                )
                doc_change = "NEW" if prev is not None else "BASELINE"
                if prev is not None:
                    changes_detected += 1
                    cur.execute(
                        "INSERT INTO change_events (run_id, source_id, change_type, details, detected_at) VALUES (?, ?, ?, ?, ?)",
                        (run_id, sid, "NEW_DOCUMENT", d["url"], checked_at),
                    )
            else:
                cur.execute(
                    "UPDATE documents SET doc_date = ?, date_precision = ?, last_seen_run = ? WHERE id = ?",
                    (d["doc_date"], d["date_precision"], run_id, existing[0]),
                )
                doc_change = "EXISTING"

            catalog_rows.append({
                "source_id": sid,
                "agency": agency,
                "source_name": name,
                "doc_url": d["url"],
                "doc_title": d["title"],
                "doc_type": d["doc_type"],
                "doc_date": d["doc_date"],
                "date_precision": d["date_precision"],
                "change_status": doc_change,
                "run_id": run_id,
                "checked_at": checked_at,
            })

        source_rows_for_export.append({
            "id": sid,
            "agency": agency,
            "name": name,
            "url": url,
            "final_url": final_url,
            "http_status": http_status,
            "official_domain": official,
            "verified": verified,
            "total_links": total_links,
            "doc_links_found": len(doc_links),
            "dated_docs_found": dated_docs_count,
            "newest_doc_date": newest_doc_date,
            "is_js_only": is_js_only,
            "status_note": status_note,
            "change_status": change_status,
            "content_sha256": content_hash[:16] if content_hash else "",
            "checked_at": checked_at,
        })
        print(f"[Run {run_id}] {sid}: status={http_status} docs={len(doc_links)} dated={dated_docs_count} newest={newest_doc_date or 'N/A'} note={status_note} change={change_status}")

    if download_pdfs:
        pdf_candidates = [r for r in catalog_rows if r["doc_type"] == "PDF"]
        pdf_candidates.sort(key=lambda x: (x["doc_date"] != "", x["doc_date"]), reverse=True)
        downloaded = 0
        for item in pdf_candidates:
            if downloaded >= 5:
                break
            p_url = item["doc_url"]
            fname = f"{item['source_id']}__{os.path.basename(urlparse(p_url).path)}"
            dest = os.path.join(PDF_DOWNLOAD_DIR, fname)
            if os.path.exists(dest) and os.path.getsize(dest) > 0:
                downloaded += 1
                continue
            p_host = f"{urlparse(p_url).scheme}://{urlparse(p_url).netloc}"
            allowed, _ = check_robots(session, p_host, p_url, robots_cache)
            if not allowed:
                continue
            time.sleep(REQUEST_DELAY_SEC)
            try:
                r = session.get(p_url, timeout=25)
                if r.status_code == 200 and "pdf" in r.headers.get("Content-Type", "").lower():
                    with open(dest, "wb") as pf:
                        pf.write(r.content)
                    downloaded += 1
                    print(f"  Downloaded PDF ({downloaded}/5): {dest} ({len(r.content)} bytes)")
            except Exception as exc:
                print(f"  PDF download failed for {p_url}: {exc}")

    finished_at = datetime.now(timezone.utc).isoformat()
    cur.execute(
        "UPDATE runs SET finished_at = ?, sources_checked = ?, docs_found = ?, changes_detected = ? WHERE run_id = ?",
        (finished_at, len(sources), total_docs_seen_this_run, changes_detected, run_id),
    )
    conn.commit()
    conn.close()

    with open(os.path.join(OUTPUTS_DIR, "catalog.csv"), "w", newline="", encoding="utf-8") as f:
        fieldnames = ["source_id", "agency", "source_name", "doc_url", "doc_title", "doc_type", "doc_date", "date_precision", "change_status", "run_id", "checked_at"]
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader()
        w.writerows(catalog_rows)

    with open(os.path.join(OUTPUTS_DIR, "source_checks.csv"), "w", newline="", encoding="utf-8") as f:
        fieldnames = ["id", "agency", "name", "url", "final_url", "http_status", "official_domain", "verified", "total_links", "doc_links_found", "dated_docs_found", "newest_doc_date", "is_js_only", "status_note", "change_status", "content_sha256", "checked_at"]
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader()
        w.writerows(source_rows_for_export)

    with open(os.path.join(OUTPUTS_DIR, "retired_source_checks.csv"), "w", newline="", encoding="utf-8") as f:
        fieldnames = ["id", "agency", "url", "http_status", "flag_type", "replacement_url"]
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader()
        w.writerows(retired_status_rows)

    if link_check_rows:
        with open(os.path.join(OUTPUTS_DIR, "doc_link_checks.csv"), "w", newline="", encoding="utf-8") as f:
            fieldnames = ["source_id", "doc_url", "method_used", "http_status", "is_broken", "checked_at"]
            w = csv.DictWriter(f, fieldnames=fieldnames)
            w.writeheader()
            w.writerows(link_check_rows)

    with open(os.path.join(OUTPUTS_DIR, "tracker_flags.json"), "w", encoding="utf-8") as f:
        json.dump(tracker_flags, f, indent=2)

    broken_links_count = sum(r["is_broken"] for r in link_check_rows)
    run_info = {
        "run_id": run_id,
        "mode": mode,
        "started_at": started_at,
        "finished_at": finished_at,
        "sources_checked": len(sources),
        "retired_sources_checked": len(retired_status_rows),
        "docs_found": total_docs_seen_this_run,
        "doc_links_checked": len(link_check_rows),
        "broken_doc_links": broken_links_count,
        "changes_detected": changes_detected,
        "tracker_flags_count": len(tracker_flags),
    }
    with open(os.path.join(OUTPUTS_DIR, "last_tracker_run.json"), "w", encoding="utf-8") as f:
        json.dump(run_info, f, indent=2)
    return run_info


def main():
    parser = argparse.ArgumentParser(description="NYC Gov Data Intelligence Tracker")
    parser.add_argument("--mode", choices=["daily", "check"], default="daily", help="Run mode (daily runs full link checks; check skips doc link checks unless requested)")
    parser.add_argument("--skip-link-checks", action="store_true", help="Skip checking individual document URLs")
    args = parser.parse_args()
    check_links = (args.mode == "daily") and (not args.skip_link_checks)
    info = run_tracker(mode=args.mode, check_doc_links=check_links, download_pdfs=True)
    print("Tracker run complete:", json.dumps(info))


if __name__ == "__main__":
    main()
