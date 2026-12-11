# Methods, Definitions, and Assumptions

## 1. Operational Definitions
- **Official Source (`official_domain = yes`)**: Hostname is `nyc.gov`, `*.nyc.gov`, `cityofnewyork.us`, or `*.cityofnewyork.us`.
- **Verified (`verified = yes`)**: Confirmed via polite HTTP inspection (`requests.Session`, `User-Agent: NYC-Gov-Data-Intelligence-Tracker/1.1`, `2.5s` delay) to return `HTTP 200`. Retired `404` URLs are moved to `retired_sources.csv` (`STALE_SOURCE_URL`).
- **Complete**:
  - *Datasets*: Measured by per-column non-empty rate (`100 - null_or_empty_pct`), exact row duplicates (`blake2b` 12-byte digests), key duplicates, and monthly/weekday date coverage.
  - *Web sources*: Whether static HTML or official JSON feeds expose document links directly vs rendering via client-side JavaScript (`content-loader.js`).
- **Up to Date**:
  - *Web sources*: Tracked across runs in SQLite (`tracker.db`), using `date_precision` (`day`, `month`, `year`, `none`) so year-only filenames stay `NULL` (`""`) and `newest_doc_date` uses only real `day`/`month` dates. Historical update cadence is measured directly from confirmed 2024–2026 CPC meeting dates, BSA/LPC 2027 calendars, and monthly City Record hearing counts.
  - *Datasets*: Measured via `min`/`max` dates in key timestamp columns.

## 2. Date Parsing & Validation (`tracker.py`, `scripts/task3d_date_validation.py`)
- **Date Extraction**: Applies ordered regexes from `day` precision (`YYYY-MM-DD`, `Month Day, Year`, `MM-DD-YYYY`, `MM-DD-YY`, `MMDDYYYY`, lookaround `(?<!\d)YYMMDD(?!\d)` for underscore-delimited filenames like `adminnotice_260623_...`, `YYYYMMDD`), to `month` precision (`Month YYYY`), to `year` precision (returns `""` with `date_precision="year"`).
- **30-Doc Validation**: Randomly sampled 30 catalog PDFs (`seed=42`), derived true dates directly from PDF text (with Tesseract OCR fallback), and verified `27 / 30` (`90.0%`) exact agreement. Known weaknesses: undated filenames whose PDF body contains a revision date (`2/30`), and filenames whose publication date differs by days from an event date mentioned inside the PDF (`1/30`).

## 3. Link Auditing & Polite Scraping
- Checks `<host>/robots.txt` once per host before any request (`www.nyc.gov` disallows only `/html/misc/`; `s-media.nyc.gov` and `apps.nyc.gov` return `404`, meaning no disallow rules).
- Enforces `2.5s` delay between requests.
- Separates `STALE_SOURCE_URL` (source pages returning `404` in `retired_sources.csv`) from `BROKEN_DOCUMENT_LINK` (up to `25` document links per live source checked via `HEAD`, falling back to `GET` on `403`/`405`/`501`).

## 4. Large-Dataset Streaming, ULURP Matching & BBL Cross-Checks
- **Chunked Streaming (`chunksize=50,000`, `dtype=str`, `keep_default_na=False`)**: Streams `City_Record_Online.csv` (508.4 MB), `pluto_26v3.csv` (435.5 MB), `zap_projectbbls.csv` (11.65 MB), and `zap_projects.csv` (9.24 MB).
- **ULURP Matching (`scripts/task2_cpc_pdfs_and_ulurp.py`)**: Confirms 2024–2026 CPC `YYYY-MM-DDcal.pdf` candidates via polite `HEAD` (`68/68` HTTP 200), processes `36` evenly spaced PDFs (`12` per year) with `pdfplumber` (+`pytesseract` OCR if `<50` chars), extracts ULURP numbers across spaces/newlines, normalizes by removing spaces, and joins against `zap_projects.csv` (`ulurp_numbers` split on `;`). Unmatched items are categorized against `zap_projects.csv` by prefix-stripped core+suffix (`format_difference_prefix_mismatch`), 6-digit core (`different_suffix`), or `project_not_in_zap`.
- **BBL Matching (`scripts/crosscheck_bbl_pluto.py`, `scripts/test_5b_unmatched_bbls.py`)**: Strips `.0+` trailing float suffixes from PLUTO `bbl` (`858,312` rows), checks 10-digit numeric format + borough `1–5`, and cross-checks unmatched ZAP BBLs against `PLUTOChangeFile26v3` (`pluto_removed_records.csv`), Socrata Digital Tax Map tables (`p8u6-a6it`, `eguu-7ie3`, `ag5u-vnw2`, `mdja-si6a`), active PLUTO blocks, and `zap_projects.csv`.

## 5. Hypothesis Testing Standard (5a–5f)
Every claim is evaluated with an explicit hypothesis, deterministic code test, exact counts/rates, and verdict (`CONFIRMED`, `REJECTED`, or `PARTLY EXPLAINED` with % explained, % unexplained, and follow-up test on the remainder).
