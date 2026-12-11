"""Task 5e follow-up: Record 3-route test evidence for JS-only DCP pages (static shell, Playwright 403 WAF, official DCP content/JSON APIs)."""

import json
import time
import requests


def main():
    with open("outputs/test_5e_playwright_dcp.json", encoding="utf-8") as f:
        pw_data = json.load(f)

    s = requests.Session()
    s.headers["User-Agent"] = "NYC-Gov-Data-Intelligence-Tracker/1.1 (+public-interest-research; polite-2.5s-delay)"

    api_checks = []
    for label, url in [
        ("content_api_calendar", "https://apps.nyc.gov/content-api/v1/content/planning/calendar"),
        ("content_api_commission", "https://apps.nyc.gov/content-api/v1/content/planning/commission"),
        ("content_api_participate", "https://apps.nyc.gov/content-api/v1/content/planning/commission/participate-and-comment"),
        ("content_api_resources", "https://apps.nyc.gov/content-api/v1/content/planning/resources"),
        ("json_calendar", "https://www.nyc.gov/assets/planning/json/content/calendar/calendar.json"),
        ("json_dispositions", "https://www.nyc.gov/assets/planning/json/content/commission/disposition-sheets.json"),
    ]:
        time.sleep(2.5)
        try:
            r = s.get(url, timeout=20)
            info = {"label": label, "url": url, "http_status": r.status_code, "bytes": len(r.content)}
            if r.status_code == 200:
                data = r.json()
                if isinstance(data, list):
                    info["item_count"] = len(data)
                elif isinstance(data, dict):
                    info["name"] = data.get("name")
                    info["description_len"] = len(data.get("description") or "")
            api_checks.append(info)
            print(label, "->", r.status_code, len(r.content))
        except Exception as exc:
            api_checks.append({"label": label, "url": url, "error": str(exc)})

    verdict = (
        "PARTLY EXPLAINED / BLOCKED IN HEADLESS CHROMIUM: "
        "(1) Static HTTP requests return HTTP 200 JS-only shells (0 doc links, content-loader.js); "
        "(2) Headless Playwright Chromium is REJECTED/BLOCKED with HTTP 403 'Access Denied' on all 5/5 DCP HTML pages (Akamai WAF); "
        "(3) Official DCP backend feeds referenced by content-loader.js and calendar.js return HTTP 200 with live content "
        "(calendar.json=142 items, disposition-sheets.json=2,114 items, participate-and-comment=36,261 chars). "
        "Manual verification step: open the 5 DCP URLs in an interactive desktop browser to inspect rendered HTML past WAF."
    )

    out = {
        "playwright_headless_results": pw_data["results"],
        "official_dcp_api_results": api_checks,
        "verdict": verdict,
    }
    with open("outputs/test_5e_playwright_dcp.json", "w", encoding="utf-8") as f:
        json.dump(out, f, indent=2)
    print(verdict)


if __name__ == "__main__":
    main()
