# Local Government Data Intelligence Tracker (NYC)

A reproducible Python data-engineering and public-records QA pipeline that catalogs official New York City government sources, monitors them politely across timed SQLite-backed runs, streams multi-hundred-megabyte NYC open datasets in chunks, parses official PDFs (`pdfplumber` + Tesseract OCR fallback), and cross-checks public notices, ULURP dockets, and zoning BBL records against authoritative open datasets.

> **Note:** No frontend, dashboard, or web app is included. Everything runs as CLI Python scripts producing structured CSV, JSON, SQLite, and Markdown outputs in `outputs/`.

---

## Purpose
1. **Source Registry & Link Auditing (`sources.csv`, `retired_sources.csv`, `tracker.py`)**: Track active `nyc.gov` endpoints, isolate retired `404` URLs (`STALE_SOURCE_URL`), flag JS-only shells (`JS_ONLY_SOURCE`), and verify up to 25 document links per live source (`HEAD`, with `GET` fallback) for `BROKEN_DOCUMENT_LINK`.
2. **Change Detection & Daily Scheduling (`tracker.db`, `.github/workflows/tracker_daily.yml`)**: Detect HTTP status, SHA-256 content, and document list diffs across runs (`--mode daily` / `--mode check`).
3. **Chunked Dataset Profiling (`scripts/profile_datasets.py`)**: Stream `City_Record_Online.csv` (~508 MB), `pluto_26v3.csv` (~435 MB), `zap_projectbbls.csv` (~11.6 MB), and `zap_projects.csv` (~9.2 MB) in 50,000-row chunks.
4. **Cross-Checking & Hypothesis Testing**:
   - **ULURP vs ZAP (`scripts/task2_cpc_pdfs_and_ulurp.py`)**: Verify 2024–2026 CPC public meeting PDFs via polite `HEAD` requests, extract ULURP numbers from 36 PDFs across 2024–2026, normalize to ZAP format, categorize every unmatched item, and measure agency cadence.
   - **ZAP BBL vs PLUTO (`scripts/crosscheck_bbl_pluto.py`, `scripts/test_5b_unmatched_bbls.py`)**: Audit BBL formatting and test unmatched BBL root causes against `PLUTOChangeFile26v3`, Socrata Digital Tax Map tables (`p8u6-a6it`, `eguu-7ie3`, `ag5u-vnw2`, `mdja-si6a`), and `zap_projects.csv`.
   - **City Record Audits (`scripts/crosscheck_city_record.py`, `scripts/test_5a_*.py`, `test_5c_*.py`, `test_5f_*.py`)**: Verify `StartDate > EndDate` against Socrata `dg92-zbpx` metadata, classify missing weekdays with `holidays`, and normalize `313` agency name strings.

---

## Definitions
- **Official (`official_domain = yes`)**: Hostname is `nyc.gov`, `*.nyc.gov`, `cityofnewyork.us`, or `*.cityofnewyork.us`.
- **Complete**:
  - *Datasets*: Per-column non-empty rate, exact and key duplicates, and continuous calendar coverage (`288/288` months).
  - *Web sources*: Whether static HTML/JSON exposes document links vs client-side JS shells (`content-loader.js`).
- **Up to Date**:
  - *Web sources*: SHA-256 content diffs across `tracker.py` runs, `date_precision`-aware parsed doc dates (`day`/`month`/`year`/`none` — year-only filenames never become `YYYY-01-01`), and historical meeting cadence intervals.
  - *Datasets*: Observed `min`/`max` dates in authoritative date columns.

---

## How to Run
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt

# Daily tracker run (sources + retired URLs + up to 25 doc links/source)
python tracker.py --mode daily

# Profile all 4 datasets in 50,000-row chunks
python scripts/profile_datasets.py

# Cross-checks & hypothesis tests (5a-5f)
python scripts/task2_cpc_pdfs_and_ulurp.py
python scripts/extract_2027_calendar_cadence.py
python scripts/crosscheck_bbl_pluto.py
python scripts/crosscheck_city_record.py
python scripts/test_5a_cityrecord_dates.py
python scripts/test_5b_unmatched_bbls.py
python scripts/test_5c_holidays.py
python scripts/test_5d_zap_contradictions.py
python scripts/test_5e_playwright_dcp.py
python scripts/finalize_5e_dcp_evidence.py
python scripts/test_5f_agency_norm.py
python scripts/task3d_date_validation.py

# Generate consolidated outputs & chart CSVs
python scripts/generate_qa_and_summary.py
python scripts/build_chart_data_and_metrics.py
```

---

## Limitations
- `www.nyc.gov` Akamai WAF returns `HTTP 403 Access Denied` to headless Playwright Chromium on the 5 JS-only DCP HTML pages; however, the underlying official DCP JSON/content-api feeds (`calendar.json`, `disposition-sheets.json`, `participate-and-comment`) return `HTTP 200` with live content.
- `10,653 / 16,816` (`63.35%`) unmatched ZAP BBLs are absent from PLUTO `26v3`, `PLUTOChangeFile26v3`, and current Socrata DTM condo/sub/air tables (though `9,989` share an active PLUTO `26v3` block and `9,949` are pre-2018 projects), requiring historical DOF Digital Tax Map archives for lot-level genealogy.
- No live `nyc.gov` document change occurred during the short intra-day intervals between the 5 tracker runs (`0` changes across Runs 1–5); real cadence is established via historical meeting intervals (`14.0`-day median for CPC, `1.0`-day/`8.22`-day mean for BSA 2027, `7.0`-day median for LPC 2027).
