"""Download ZAP Project Data CSV, Socrata metadata for dg92-zbpx and hgx4-8ukb, and search Socrata catalog for tax-lot datasets."""

import json
import os
import time
import requests

USER_AGENT = "NYC-Gov-Data-Intelligence-Tracker/1.0 (+public-interest-research; polite-2.5s-delay)"


def main():
    s = requests.Session()
    s.headers.update({"User-Agent": USER_AGENT})

    # 1. Fetch City Record Socrata view metadata (dg92-zbpx)
    print("Fetching City Record Socrata metadata (dg92-zbpx)...")
    r_cr = s.get("https://data.cityofnewyork.us/api/views/dg92-zbpx.json", timeout=30)
    print("  dg92-zbpx status:", r_cr.status_code)
    if r_cr.status_code == 200:
        with open("outputs/socrata_dg92_zbpx_meta.json", "w", encoding="utf-8") as f:
            json.dump(r_cr.json(), f, indent=2)
    time.sleep(2.5)

    # 2. Fetch ZAP Project Data Socrata view metadata (hgx4-8ukb)
    print("Fetching ZAP Project Data Socrata metadata (hgx4-8ukb)...")
    r_zap_meta = s.get("https://data.cityofnewyork.us/api/views/hgx4-8ukb.json", timeout=30)
    print("  hgx4-8ukb status:", r_zap_meta.status_code)
    if r_zap_meta.status_code == 200:
        with open("outputs/socrata_hgx4_8ukb_meta.json", "w", encoding="utf-8") as f:
            json.dump(r_zap_meta.json(), f, indent=2)
    time.sleep(2.5)

    # 3. Download ZAP Project Data CSV
    zap_url = "https://data.cityofnewyork.us/api/views/hgx4-8ukb/rows.csv?accessType=DOWNLOAD"
    print(f"Downloading ZAP Project Data from {zap_url}...")
    try:
        with s.get(zap_url, stream=True, timeout=60) as r:
            print("  Download status:", r.status_code, "Content-Type:", r.headers.get("Content-Type"))
            if r.status_code == 200:
                total = 0
                with open("zap_projects.csv", "wb") as f:
                    for chunk in r.iter_content(chunk_size=1024 * 256):
                        if chunk:
                            f.write(chunk)
                            total += len(chunk)
                print(f"  Saved zap_projects.csv ({total} bytes)")
            else:
                print("  Primary download failed, trying Socrata resource endpoint...")
                r2 = s.get("https://data.cityofnewyork.us/resource/hgx4-8ukb.csv?$limit=50000", timeout=60)
                print("  Fallback status:", r2.status_code, len(r2.content))
                if r2.status_code == 200:
                    with open("zap_projects.csv", "wb") as f:
                        f.write(r2.content)
    except Exception as exc:
        print("  Download exception:", exc)
    time.sleep(2.5)

    # 4. Search Socrata catalog API for Digital Tax Map / BBL / PAD / Condo crosswalk datasets
    for q in ["Digital Tax Map", "Property Address Directory", "DOF Condominium"]:
        cat_url = f"https://api.us.socrata.com/api/catalog/v1?domains=data.cityofnewyork.us&q={requests.utils.quote(q)}&limit=10"
        r_cat = s.get(cat_url, timeout=30)
        print(f"Catalog search '{q}': status={r_cat.status_code}")
        if r_cat.status_code == 200:
            data = r_cat.json()
            slug = q.lower().replace(" ", "_")
            with open(f"outputs/socrata_catalog_{slug}.json", "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2)
            for res in data.get("results", [])[:5]:
                rsrc = res.get("resource", {})
                print(f"    {rsrc.get('id')} | {rsrc.get('name')} | {rsrc.get('type')}")
        time.sleep(2.5)


if __name__ == "__main__":
    main()
