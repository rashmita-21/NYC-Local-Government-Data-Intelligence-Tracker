# NYC Local Government Data Intelligence Tracker

A Python-based data engineering and public-records quality assurance pipeline that discovers, catalogs, monitors, and validates official New York City government data sources.

The project combines web research, automated document tracking, large-scale dataset profiling, PDF extraction, and cross-dataset validation to investigate fragmented local government information and improve its reliability.

**Tech Stack:** Python · Requests · BeautifulSoup · pdfplumber · Tesseract OCR · Pandas · SQLite · Socrata Open Data

---

## Project Overview

Local government information is distributed across multiple departments, websites, meeting portals, PDFs, and open-data platforms. This project addresses that fragmentation by building a reproducible pipeline for monitoring official sources and validating public records.

The pipeline covers **13 official NYC government sources** and combines website monitoring with large-scale dataset analysis and document-level cross-checks.

## Key Features

### 1. Official Source Registry & Link Auditing

- Catalogs official NYC government endpoints using `sources.csv`.
- Maintains a separate registry of retired URLs in `retired_sources.csv`.
- Identifies inaccessible sources, JavaScript-only pages, and broken document links.
- Checks up to 25 document links per live source using HTTP HEAD requests with GET fallback.
- Classifies issues using structured flags such as `STALE_SOURCE_URL`, `JS_ONLY_SOURCE`, and `BROKEN_DOCUMENT_LINK`.

### 2. Change Detection & Monitoring

- Uses SQLite to maintain historical tracking records across runs.
- Detects HTTP status changes, SHA-256 content changes, and document-list differences.
- Supports daily and check modes through `tracker.py`.
- Includes a GitHub Actions workflow for scheduled execution.
- Tracks document date precision (`day`, `month`, `year`, or `none`) to avoid assigning false dates to year-only filenames.

### 3. Large-Scale Dataset Profiling

Streams four NYC public datasets in **50,000-row chunks**, avoiding the need to load entire files into memory.

| Dataset | Approximate size |
|---|---:|
| City Record Online | 508 MB |
| PLUTO 26v3 | 435 MB |
| ZAP Project BBLs | 11.6 MB |
| ZAP Projects | 9.2 MB |

Profiling includes:
- Column-level completeness and missing-value analysis.
- Exact and key-based duplicate checks.
- Date-range and calendar-coverage validation.
- Record-level data-quality investigation.

### 4. PDF Extraction & ULURP Cross-Checking

- Processes City Planning Commission public meeting agenda PDFs.
- Extracts ULURP identifiers from 36 PDFs covering 2024–2026.
- Normalizes extracted identifiers to match ZAP database formats.
- Categorizes unmatched records and investigates identifier inconsistencies.
- Uses `pdfplumber` with Tesseract OCR fallback where needed.

### 5. ZAP BBL & PLUTO Validation

- Investigates unmatched ZAP Borough-Block-Lot identifiers.
- Cross-checks records against PLUTO, PLUTO Change File, and Socrata Digital Tax Map datasets.
- Tests formatting inconsistencies and potential causes of unmatched records.
- Separates confirmed findings from unresolved historical-data limitations.

### 6. City Record Data-Quality Audits

- Investigates `StartDate > EndDate` inconsistencies.
- Checks date-field definitions against official Socrata metadata.
- Classifies missing weekdays using the `holidays` library.
- Normalizes 313 agency-name strings.
- Uses hypothesis-driven scripts and automated checks to validate findings.

---

## Key Findings

| Metric | Result |
|---|---:|
| Official government sources | 13 |
| Documents catalogued | 121 |
| URLs checked for availability | 49 |
| NYC open datasets profiled | 4 |
| Records profiled | 2.1M+ |
| CPC agenda PDFs processed | 36 |
| ULURP identifiers extracted | 598 |
| ULURP matching rate | 28.8% → 85.6% |
| Automated validation checks | 16/16 passed |

### Additional Investigations

- Analyzed 983,223 City Record rows to investigate date-field inconsistencies.
- Investigated 10,653 unmatched ZAP BBL records against available PLUTO and Digital Tax Map sources.
- Examined historical meeting intervals to understand publication cadence across selected NYC government agencies.

---

## Repository Structure

```text
NYC-Local-Government-Data-Intelligence-Tracker/
│
├── tracker.py
├── sources.csv
├── retired_sources.csv
├── requirements.txt
├── README.md
│
├── scripts/
│   ├── profile_datasets.py
│   ├── task2_cpc_pdfs_and_ulurp.py
│   ├── crosscheck_bbl_pluto.py
│   ├── crosscheck_city_record.py
│   └── ...
│
├── outputs/
│   ├── CSV files
│   ├── JSON files
│   ├── SQLite databases
│   └── Markdown QA reports
│
├── reports/
│   └── Project report
│
├── presentation/
│   └── Project presentation
│
└── .github/
    └── workflows/
        └── tracker_daily.yml
```

*The structure above illustrates the intended organization; actual filenames and folders may vary.*

---

## Technologies Used

| Category | Tools |
|---|---|
| Programming | Python |
| Web extraction | Requests, BeautifulSoup |
| PDF processing | pdfplumber, Tesseract OCR |
| Data processing | Pandas |
| Database | SQLite |
| Data sources | NYC Open Data, Socrata APIs, official NYC government websites |
| Automation | GitHub Actions |
| Validation | Custom Python scripts, automated QA checks |

---

## Installation & Setup

### 1. Clone the repository

```bash
git clone https://github.com/rashmita-21/NYC-Local-Government-Data-Intelligence-Tracker.git

cd NYC-Local-Government-Data-Intelligence-Tracker
```

### 2. Create a virtual environment

**Windows PowerShell**

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

**macOS / Linux**

```bash
python -m venv .venv
source .venv/bin/activate
```

### 3. Install dependencies

```bash
pip install -r requirements.txt
```

Tesseract OCR must also be installed separately if OCR fallback is required. Ensure its executable is accessible to the Python environment.

---

## Running the Pipeline

### Daily source-tracking run

```bash
python tracker.py --mode daily
```

### Source and document checks

```bash
python tracker.py --mode check
```

### Profile NYC datasets

```bash
python scripts/profile_datasets.py
```

### Run PDF extraction and ULURP analysis

```bash
python scripts/task2_cpc_pdfs_and_ulurp.py
```

### Run cross-dataset validation

```bash
python scripts/crosscheck_bbl_pluto.py
python scripts/test_5b_unmatched_bbls.py
python scripts/crosscheck_city_record.py
```

### Generate consolidated QA outputs

```bash
python scripts/generate_qa_and_summary.py
python scripts/build_chart_data_and_metrics.py
```

Additional investigation scripts are available in the `scripts/` directory.

---

## Limitations & Research Notes

- **JavaScript-rendered pages:** Akamai WAF returns HTTP 403 responses to headless Playwright Chromium on five JavaScript-only NYC Department of City Planning pages. Underlying official DCP JSON/content API feeds remain accessible and return HTTP 200.
- **Unmatched ZAP BBL records:** 10,653 of 16,816 unmatched ZAP BBLs were absent from the checked PLUTO 26v3, PLUTO Change File 26v3, and current Socrata Digital Tax Map condo/sub/air tables. Historical Digital Tax Map archives are needed for further lot-level genealogy investigation.
- **Change detection window:** No live document changes were observed during the short intervals between the five tracker runs. Historical meeting intervals were therefore used to investigate agency publication cadence.

These limitations are documented as research findings rather than treated as confirmed data errors.

---

## Project Documentation

- **[Project Report](reports/NYC_Data_Intelligence_Project_Report.pdf)**
- **[Project Presentation](presentation/NYC_Data_Intelligence_Project_Presentation.pdf)**

*Update the file paths above if your uploaded filenames or folder structure differ.*

---

## Author

**Rashmita Perumanla**

- GitHub: [rashmita-21](https://github.com/rashmita-21)
- LinkedIn: [rashmita-perumanla](https://linkedin.com/in/rashmita-perumanla)

---

**Note:** This repository is published without an open-source license. All rights to the original project code are reserved by the author. Third-party datasets and external resources remain subject to their respective terms and conditions.
