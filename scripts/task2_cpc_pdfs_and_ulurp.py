"""Task 2: Confirm CPC 2024-2026 calendar PDFs via polite HEAD requests, parse with pdfplumber (+OCR fallback),
join ULURP numbers against zap_projects.csv, categorize all unmatched numbers, and measure cadence."""

import json
import os
import re
import time
from collections import Counter, defaultdict
from datetime import datetime
import numpy as np
import pandas as pd
import pdfplumber
import pypdfium2
import pytesseract
import requests

pytesseract.pytesseract.tesseract_cmd = r"C:\Program Files\Tesseract-OCR\tesseract.exe"
USER_AGENT = "NYC-Gov-Data-Intelligence-Tracker/1.1 (+public-interest-research; polite-2.5s-delay)"
CPC_PDF_DIR = "downloaded_pdfs/cpc"

# Match ULURP/DCP application numbers across line breaks and variable whitespace:
# e.g., "C 250086 ZMX", "N 260302\nZCM", "M 123456 ZMK", "I790001ZRY", or "260266 ZCM"
ULURP_WITH_PREFIX_RE = re.compile(r"(?<![A-Z0-9])([CNMI])\s{0,3}(\d{6})\s{0,3}([A-Z]{2,4})(?![A-Z0-9])")
ULURP_NO_PREFIX_RE = re.compile(r"(?<![A-Z0-9])(\d{6})\s{0,3}([A-Z]{3})(?![A-Z0-9])")
DATE_FROM_URL_RE = re.compile(r"(\d{4}-\d{2}-\d{2})cal\.pdf$")


def interval_stats(dates_sorted: list[datetime]) -> dict:
    if len(dates_sorted) < 2:
        return {"count": len(dates_sorted), "intervals_count": 0, "min_days": None, "p25_days": None, "median_days": None, "mean_days": None, "p75_days": None, "max_days": None}
    diffs = [(dates_sorted[i] - dates_sorted[i - 1]).days for i in range(1, len(dates_sorted))]
    arr = np.array(diffs, dtype=np.int64)
    return {
        "count": len(dates_sorted),
        "intervals_count": len(diffs),
        "min_days": int(arr.min()),
        "p25_days": float(np.percentile(arr, 25)),
        "median_days": float(np.median(arr)),
        "mean_days": round(float(arr.mean()), 2),
        "p75_days": float(np.percentile(arr, 75)),
        "max_days": int(arr.max()),
        "all_intervals_days": diffs,
    }


def main():
    os.makedirs(CPC_PDF_DIR, exist_ok=True)
    session = requests.Session()
    session.headers.update({"User-Agent": USER_AGENT})

    # 1. Build candidate 2024-2026 CPC calendar PDF URLs from official DCP JSON feeds
    with open("outputs/dcp_calendar.json", encoding="utf-8") as f:
        cal = json.load(f)
    with open("outputs/dcp_disposition_sheets.json", encoding="utf-8") as f:
        disp = json.load(f)

    cand_urls = set()
    for x in cal:
        u = (x.get("calendarLink") or "").strip().replace("public-meetings//", "public-meetings/")
        if re.search(r"/202[456]-\d{2}-\d{2}cal\.pdf$", u):
            cand_urls.add(u)
    for x in disp:
        u = (x.get("dispo") or "").strip().replace("public-meetings//", "public-meetings/")
        if re.search(r"/202[456]-\d{2}-\d{2}cal\.pdf$", u):
            cand_urls.add(u)
    cand_urls = sorted(cand_urls)
    print(f"Candidate 2024-2026 CPC cal.pdf URLs: {len(cand_urls)}")

    # 2. Polite HEAD verification (keep ONLY HTTP 200)
    head_cache_path = "outputs/cpc_pdf_head_checks.json"
    if os.path.exists(head_cache_path):
        with open(head_cache_path, encoding="utf-8") as f:
            head_results = json.load(f)
    else:
        head_results = []
        for idx, u in enumerate(cand_urls, 1):
            time.sleep(2.5)
            try:
                r = session.head(u, timeout=20, allow_redirects=True)
                st = r.status_code
                clen = int(r.headers.get("Content-Length") or 0)
            except Exception as exc:
                st = f"ERR:{type(exc).__name__}"
                clen = 0
            head_results.append({"url": u, "http_status": st, "content_length": clen})
            if idx % 10 == 0 or st != 200:
                print(f"  HEAD {idx}/{len(cand_urls)}: {os.path.basename(u)} -> {st}")
        with open(head_cache_path, "w", encoding="utf-8") as f:
            json.dump(head_results, f, indent=2)

    confirmed = [x["url"] for x in head_results if x["http_status"] == 200]
    print(f"Confirmed HTTP 200 CPC PDFs (2024-2026): {len(confirmed)} / {len(head_results)}")

    # Pick 36 confirmed PDFs spread evenly across 2024, 2025, 2026 (12 per year)
    selected_urls = []
    for yr in ("2024", "2025", "2026"):
        yr_urls = [u for u in confirmed if f"/{yr}-" in u]
        if len(yr_urls) <= 12:
            selected_urls.extend(yr_urls)
        else:
            step = len(yr_urls) / 12.0
            picks = [yr_urls[int(i * step)] for i in range(12)]
            selected_urls.extend(picks)
    print(f"Selected {len(selected_urls)} confirmed PDFs across 2024-2026 for full extraction.")

    # 3. Download selected PDFs politely (with retry/backoff & 90s timeout for large PDFs)
    downloaded_files = []
    for u in selected_urls:
        fname = os.path.basename(u)
        dest = os.path.join(CPC_PDF_DIR, fname)
        if not (os.path.exists(dest) and os.path.getsize(dest) > 0):
            ok_dl = False
            for attempt in range(1, 4):
                time.sleep(2.5 if attempt == 1 else 5.0)
                try:
                    r = session.get(u, timeout=90)
                    if r.status_code == 200:
                        with open(dest, "wb") as pf:
                            pf.write(r.content)
                        print(f"  Downloaded {fname} ({len(r.content)} B)")
                        ok_dl = True
                        break
                    else:
                        print(f"  Failed download {fname}: HTTP {r.status_code}")
                        break
                except Exception as exc:
                    print(f"  Attempt {attempt} error for {fname}: {type(exc).__name__}: {exc}")
            if not ok_dl:
                continue
        downloaded_files.append((u, dest))

    # 4. Build ZAP Project Data ULURP indices
    zp = pd.read_csv(
        "zap_projects.csv",
        usecols=["project_id", "project_name", "project_status", "ulurp_non", "ulurp_numbers", "ceqr_number", "actions"],
        dtype=str,
        keep_default_na=False,
    )
    zap_exact_map = defaultdict(list)       # e.g. "C250086ZMX" -> [project_id, ...]
    zap_core_suffix_map = defaultdict(list) # e.g. "250086ZMX" -> [(ulurp, project_id), ...]
    zap_core_6digit_map = defaultdict(list) # e.g. "250086" -> [(ulurp, project_id), ...]
    zap_valid_suffixes = set()

    for row in zp.itertuples(index=False):
        raw_u = (row.ulurp_numbers or "").strip()
        if not raw_u:
            continue
        for token in re.split(r"[;,\s]+", raw_u):
            t = re.sub(r"\s+", "", token).upper()
            if not t:
                continue
            zap_exact_map[t].append(row.project_id)
            m1 = re.match(r"^([CNMI])(\d{6})([A-Z]{2,4})$", t)
            m2 = re.match(r"^(\d{6})([A-Z]{2,4})$", t)
            if m1:
                zap_core_suffix_map[m1.group(2) + m1.group(3)].append((t, row.project_id))
                zap_core_6digit_map[m1.group(2)].append((t, row.project_id))
                zap_valid_suffixes.add(m1.group(3))
            elif m2:
                zap_core_suffix_map[m2.group(1) + m2.group(2)].append((t, row.project_id))
                zap_core_6digit_map[m2.group(1)].append((t, row.project_id))
                zap_valid_suffixes.add(m2.group(2))

    # 5. Extract text (+OCR if image-only) and ULURP numbers from each PDF
    image_only_pdfs = 0
    ocr_applied_pdfs = 0
    total_mentions = 0
    unique_extracted = defaultdict(set)  # norm_ulurp -> set(pdf_filenames)
    raw_examples = {}
    pdf_details = []

    for u, fpath in downloaded_files:
        fname = os.path.basename(fpath)
        pages_cnt = 0
        total_chars = 0
        full_text_parts = []
        with pdfplumber.open(fpath) as pdf:
            pages_cnt = len(pdf.pages)
            for p in pdf.pages:
                txt = p.extract_text() or ""
                total_chars += len(txt.strip())
                full_text_parts.append(txt)

        used_ocr = False
        if total_chars < 50:
            image_only_pdfs += 1
            used_ocr = True
            ocr_applied_pdfs += 1
            ocr_parts = []
            pdoc = pypdfium2.PdfDocument(fpath)
            for pi in range(len(pdoc)):
                img = pdoc[pi].render(scale=2).to_pil()
                ocr_parts.append(pytesseract.image_to_string(img))
            full_text = "\n".join(ocr_parts)
        else:
            full_text = "\n".join(full_text_parts)

        # Normalize soft linebreaks inside tokens
        found_in_pdf = set()
        for m in ULURP_WITH_PREFIX_RE.finditer(full_text):
            raw_str = re.sub(r"\s+", " ", m.group(0)).strip()
            norm = f"{m.group(1)}{m.group(2)}{m.group(3)}".upper()
            total_mentions += 1
            found_in_pdf.add(norm)
            unique_extracted[norm].add(fname)
            raw_examples.setdefault(norm, raw_str)

        for m in ULURP_NO_PREFIX_RE.finditer(full_text):
            # Only capture no-prefix 6digit+3letter if suffix is a known ZAP ULURP suffix (avoids false positives like "100014 NYC")
            suf = m.group(2).upper()
            if suf in zap_valid_suffixes:
                norm = f"{m.group(1)}{suf}"
                # Avoid double-counting if already captured with prefix
                if not any(norm == x[1:] for x in found_in_pdf if len(x) > len(norm)):
                    raw_str = re.sub(r"\s+", " ", m.group(0)).strip()
                    total_mentions += 1
                    found_in_pdf.add(norm)
                    unique_extracted[norm].add(fname)
                    raw_examples.setdefault(norm, raw_str)

        pdf_details.append({
            "filename": fname,
            "url": u,
            "pages": pages_cnt,
            "extracted_chars": total_chars,
            "used_ocr": used_ocr,
            "unique_ulurps_in_pdf": len(found_in_pdf),
        })

    # 6. Join unique extracted ULURP numbers against ZAP and categorize EVERY unmatched item
    matched_cnt = 0
    unmatched_cnt = 0
    unmatched_categories = Counter()
    crosscheck_rows = []

    for norm in sorted(unique_extracted.keys()):
        pdfs_str = ";".join(sorted(unique_extracted[norm]))
        raw_ex = raw_examples[norm]
        if norm in zap_exact_map:
            matched_cnt += 1
            crosscheck_rows.append({
                "ulurp_normalized": norm,
                "raw_example": raw_ex,
                "pdf_count": len(unique_extracted[norm]),
                "pdfs_sample": ";".join(sorted(unique_extracted[norm])[:5]),
                "match_status": "MATCHED",
                "mismatch_category": "",
                "zap_project_ids": ";".join(sorted(set(zap_exact_map[norm]))),
                "notes": "Exact match after removing whitespace",
            })
            continue

        unmatched_cnt += 1
        # Categorize reason from ZAP data
        m_pre = re.match(r"^([CNMI])(\d{6})([A-Z]{2,4})$", norm)
        m_nopre = re.match(r"^(\d{6})([A-Z]{2,4})$", norm)
        core_suf = (m_pre.group(2) + m_pre.group(3)) if m_pre else (m_nopre.group(1) + m_nopre.group(2) if m_nopre else "")
        core_6 = m_pre.group(2) if m_pre else (m_nopre.group(1) if m_nopre else "")

        if core_suf and core_suf in zap_core_suffix_map:
            cat = "format_difference_prefix_mismatch"
            z_hits = zap_core_suffix_map[core_suf]
            note = f"Core+suffix matches ZAP entry {z_hits[0][0]} (project {z_hits[0][1]})"
            z_ids = ";".join(sorted({p for _, p in z_hits}))
        elif core_6 and core_6 in zap_core_6digit_map:
            cat = "different_suffix"
            z_hits = zap_core_6digit_map[core_6]
            note = f"6-digit core matches ZAP entry with different suffix: {z_hits[0][0]} (project {z_hits[0][1]})"
            z_ids = ";".join(sorted({p for _, p in z_hits}))
        else:
            cat = "project_not_in_zap"
            note = "No matching ULURP number, prefix-variant, or 6-digit core in zap_projects.csv"
            z_ids = ""

        unmatched_categories[cat] += 1
        crosscheck_rows.append({
            "ulurp_normalized": norm,
            "raw_example": raw_ex,
            "pdf_count": len(unique_extracted[norm]),
            "pdfs_sample": ";".join(sorted(unique_extracted[norm])[:5]),
            "match_status": "UNMATCHED",
            "mismatch_category": cat,
            "zap_project_ids": z_ids,
            "notes": note,
        })

    pd.DataFrame(crosscheck_rows).to_csv("outputs/crosscheck_ulurp_zap.csv", index=False)

    total_unique = len(unique_extracted)
    match_pct = round(matched_cnt / total_unique * 100, 4) if total_unique else 0.0

    # 7. Task 2e: Cadence tests (CPC confirmed 2024-2026 PDFs, BSA & LPC docs, City Record monthly)
    cpc_dates = sorted(
        datetime.strptime(DATE_FROM_URL_RE.search(u).group(1), "%Y-%m-%d")
        for u in confirmed
        if DATE_FROM_URL_RE.search(u)
    )
    cpc_cadence = interval_stats(cpc_dates)

    # BSA & LPC scheduled dates from their 2027 annual calendars + posted docs
    bsa_doc_dates = []
    lpc_doc_dates = []
    with open("outputs/catalog.csv", encoding="utf-8") as f:
        import csv as _csv
        for r in _csv.DictReader(f):
            if r["date_precision"] == "day" and r["doc_date"]:
                dt = datetime.strptime(r["doc_date"], "%Y-%m-%d")
                if r["source_id"].startswith("bsa"):
                    bsa_doc_dates.append(dt)
                elif r["source_id"].startswith("lpc"):
                    lpc_doc_dates.append(dt)

    # Also extract 2027 BSA meeting dates directly from downloaded_pdfs/bsa_upcoming__2027_bsa_public_hearing_calendar.pdf
    bsa_2027_dates = []
    bsa_cal_path = "downloaded_pdfs/bsa_upcoming__2027_bsa_public_hearing_calendar.pdf"
    if os.path.exists(bsa_cal_path):
        with pdfplumber.open(bsa_cal_path) as pdf:
            txt = "\n".join(p.extract_text() or "" for p in pdf.pages)
        # Look for month + day patterns in 2027 calendar
        for m in re.finditer(r"\b(January|February|March|April|May|June|July|August|September|October|November|December)\s+(\d{1,2})\b", txt):
            try:
                bsa_2027_dates.append(datetime.strptime(f"{m.group(1)} {m.group(2)} 2027", "%B %d %Y"))
            except ValueError:
                pass
        # Also tabular format like "Jan 12, 13" or "12, 13" — inspect if needed
    bsa_2027_dates = sorted(set(bsa_2027_dates))

    # Extract LPC 2027 calendar dates from downloaded_pdfs/lpc_hearings__2027-lpc-calendar.pdf
    lpc_2027_dates = []
    lpc_cal_path = "downloaded_pdfs/lpc_hearings__2027-lpc-calendar.pdf"
    if os.path.exists(lpc_cal_path):
        with pdfplumber.open(lpc_cal_path) as pdf:
            txt = "\n".join(p.extract_text() or "" for p in pdf.pages)
        for m in re.finditer(r"\b(January|February|March|April|May|June|July|August|September|October|November|December)\s+(\d{1,2})\b", txt):
            try:
                lpc_2027_dates.append(datetime.strptime(f"{m.group(1)} {m.group(2)} 2027", "%B %d %Y"))
            except ValueError:
                pass
    lpc_2027_dates = sorted(set(lpc_2027_dates))

    # City Record monthly cadence
    hm_df = pd.read_csv("outputs/charts/cityrecord_notices_by_month.csv")
    cr_cadence = {
        "months_covered": int(len(hm_df)),
        "cpc_min_per_month": int(hm_df["city_planning_hearings"].min()),
        "cpc_median_per_month": float(hm_df["city_planning_hearings"].median()),
        "cpc_mean_per_month": round(float(hm_df["city_planning_hearings"].mean()), 2),
        "cpc_max_per_month": int(hm_df["city_planning_hearings"].max()),
        "bsa_min_per_month": int(hm_df["bsa_hearings"].min()),
        "bsa_median_per_month": float(hm_df["bsa_hearings"].median()),
        "bsa_mean_per_month": round(float(hm_df["bsa_hearings"].mean()), 2),
        "bsa_max_per_month": int(hm_df["bsa_hearings"].max()),
    }

    cadence_summary = {
        "cpc_confirmed_2024_2026": cpc_cadence,
        "bsa_posted_doc_dates": interval_stats(sorted(set(bsa_doc_dates))),
        "bsa_2027_calendar_dates": interval_stats(bsa_2027_dates),
        "lpc_posted_doc_dates": interval_stats(sorted(set(lpc_doc_dates))),
        "lpc_2027_calendar_dates": interval_stats(lpc_2027_dates),
        "city_record_monthly_hearings": cr_cadence,
    }

    # Chart CSVs: ulurp_match_result.csv and meeting_interval_distribution.csv
    ulurp_chart = [
        {"category": "MATCHED", "count": matched_cnt, "pct": match_pct},
    ]
    for cat, cnt in unmatched_categories.most_common():
        ulurp_chart.append({
            "category": f"UNMATCHED:{cat}",
            "count": cnt,
            "pct": round(cnt / total_unique * 100, 4) if total_unique else 0.0,
        })
    pd.DataFrame(ulurp_chart).to_csv("outputs/charts/ulurp_match_result.csv", index=False)

    interval_rows = []
    for label, st in [
        ("CPC_confirmed_2024_2026_meetings", cpc_cadence),
        ("BSA_posted_docs", cadence_summary["bsa_posted_doc_dates"]),
        ("BSA_2027_calendar", cadence_summary["bsa_2027_calendar_dates"]),
        ("LPC_posted_docs", cadence_summary["lpc_posted_doc_dates"]),
        ("LPC_2027_calendar", cadence_summary["lpc_2027_calendar_dates"]),
    ]:
        interval_rows.append({
            "series": label,
            "dates_count": st["count"],
            "intervals_count": st["intervals_count"],
            "min_days": st["min_days"],
            "p25_days": st["p25_days"],
            "median_days": st["median_days"],
            "mean_days": st["mean_days"],
            "p75_days": st["p75_days"],
            "max_days": st["max_days"],
        })
    pd.DataFrame(interval_rows).to_csv("outputs/charts/meeting_interval_distribution.csv", index=False)

    summary = {
        "candidate_2024_2026_urls": len(cand_urls),
        "confirmed_http_200_urls": len(confirmed),
        "pdfs_processed": len(downloaded_files),
        "image_only_pdfs_count": image_only_pdfs,
        "ocr_applied_pdfs_count": ocr_applied_pdfs,
        "total_ulurp_mentions_extracted": total_mentions,
        "unique_ulurps_extracted": total_unique,
        "matched_count": matched_cnt,
        "unmatched_count": unmatched_cnt,
        "match_rate_pct": match_pct,
        "unmatched_categories": dict(unmatched_categories),
        "pdf_details": pdf_details,
        "cadence": cadence_summary,
    }
    with open("outputs/crosscheck_ulurp_zap_summary.json", "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2)

    print(f"ULURP Cross-check complete: PDFs={len(downloaded_files)}, Mentions={total_mentions}, Unique={total_unique}, Matched={matched_cnt}/{total_unique} ({match_pct}%)")
    print("Unmatched categories:", dict(unmatched_categories))
    print("CPC cadence:", {k: v for k, v in cpc_cadence.items() if k != "all_intervals_days"})


if __name__ == "__main__":
    main()
