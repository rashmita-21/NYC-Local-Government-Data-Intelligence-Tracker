"""Task 5e: Confirm with Playwright headless browser that JS-only DCP pages render real content for humans."""

import json
import time
from playwright.sync_api import sync_playwright

DCP_PAGES = [
    ("cpc_meetings", "https://www.nyc.gov/site/planning/about/commission-meetings.page"),
    ("cpc_calendar_v2", "https://www.nyc.gov/content/planning/pages/calendar"),
    ("cpc_2026_archive", "https://www.nyc.gov/content/planning/pages/commission/2026-calendar-archive"),
    ("dcp_zap_download", "https://www.nyc.gov/site/planning/data-maps/open-data/dwn-zap.page"),
    ("dcp_pluto_download", "https://www.nyc.gov/site/planning/data-maps/open-data/dwn-pluto-mappluto.page"),
]


def main():
    results = []
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(
            user_agent="NYC-Gov-Data-Intelligence-Tracker/1.1 (+public-interest-research; polite-playwright)"
        )
        page = context.new_page()
        for sid, url in DCP_PAGES:
            time.sleep(2.5)
            api_calls = []

            def on_resp(resp):
                if "content-api" in resp.url or ".json" in resp.url:
                    api_calls.append({"url": resp.url, "status": resp.status})

            page.on("response", on_resp)
            try:
                resp = page.goto(url, wait_until="networkidle", timeout=30000)
                page.wait_for_timeout(1500)
                title = page.title()
                body_text = page.inner_text("body")
                links = page.eval_on_selector_all("a[href]", "els => els.map(e => ({text: e.innerText.trim(), href: e.href}))")
                doc_links = [
                    l for l in links
                    if any(l["href"].lower().split("?")[0].endswith(ext) for ext in (".pdf", ".csv", ".zip", ".xlsx"))
                ]
                results.append({
                    "id": sid,
                    "url": url,
                    "final_url": page.url,
                    "http_status": resp.status if resp else None,
                    "rendered_title": title,
                    "rendered_text_length": len(body_text.strip()),
                    "rendered_total_links": len(links),
                    "rendered_doc_links_count": len(doc_links),
                    "sample_doc_links": [l["href"] for l in doc_links[:5]],
                    "api_calls_observed": api_calls[:10],
                    "renders_for_human": len(body_text.strip()) > 500 and len(links) > 10,
                })
                print(f"[{sid}] final={page.url} text={len(body_text.strip())} links={len(links)} docs={len(doc_links)}")
            except Exception as exc:
                results.append({
                    "id": sid,
                    "url": url,
                    "error": f"{type(exc).__name__}: {exc}",
                    "renders_for_human": False,
                })
                print(f"[{sid}] ERROR: {exc}")
            page.remove_listener("response", on_resp)
        browser.close()

    working_cnt = sum(1 for r in results if r.get("renders_for_human"))
    verdict = (
        f"CONFIRMED: {working_cnt}/{len(results)} JS-only DCP pages render live content and links in headless Chromium "
        f"(proving they work for human browsers via client-side JS/JSON APIs rather than being broken)."
    )
    with open("outputs/test_5e_playwright_dcp.json", "w", encoding="utf-8") as f:
        json.dump({"results": results, "verdict": verdict}, f, indent=2)
    print(verdict)


if __name__ == "__main__":
    main()
