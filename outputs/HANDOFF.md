# HANDOFF — Local Government Data Intelligence Tracker (NYC)

> **Automated Verification Result (`scripts/verify_numbers.py` / `outputs/verification_result.json`):** **PASSED (`16 / 16` assertions matched exactly)** across `tracker.db`, `outputs/run_summary.json`, `outputs/flags.csv`, `outputs/catalog.csv`, `outputs/crosscheck_ulurp_zap.csv`, `outputs/crosscheck_bbl_pluto_summary.json`, `outputs/test_5a..5f`, `outputs/task3d_date_validation.json`, and `outputs/charts/*.csv`.

---

## 1. Project Description
The **Local Government Data Intelligence Tracker (NYC)** is a CLI-only Python data-engineering, web-monitoring, and public-records QA pipeline for New York City open data and agency portals. It tracks official `nyc.gov` endpoints across timed SQLite-backed runs (`--mode daily` + `.github/workflows/tracker_daily.yml`, `2.5s` delay, `robots.txt`-compliant), isolates stale `404` URLs from live document link checks, extracts precision-tagged dates from PDF titles/URLs, streams four NYC open datasets (`City_Record_Online.csv`, `pluto_26v3.csv`, `zap_projectbbls.csv`, `zap_projects.csv`) in `50,000`-row chunks, parses `36` confirmed 2024–2026 City Planning Commission agenda PDFs via `pdfplumber` to cross-check ULURP numbers against ZAP, and runs deterministic hypothesis tests with verdicts across every identified anomaly.

---

## 2. What Was Run, When, and in What Environment
- **Environment:** Windows (`os.name = nt`), Python `3.12.0` (`.venv`), `requests==2.34.2`, `beautifulsoup4==4.15.0`, `pandas==3.1.2`, `pdfplumber==0.11.11`, `openpyxl==3.1.5`, `holidays==0.110`, `playwright==1.66.0` (Chromium v1259), `pytesseract==0.3.13` (`Tesseract 5.5.0.20241111`).
- **Workspace:** `C:\Users\rashm\Downloads\Local Government Data Intelligence Tracker`
- **Timeline (2026-12-11 UTC / IST):**
  - **Baseline Tracker Runs 1–2:** Run 1 (`08:12:09Z`–`08:13:20Z`), Run 2 (`08:17:26Z`–`08:18:13Z`): `14` sources, `24` docs (`11` dated, including `5` fake `YYYY-01-01`).
  - **ZAP Project Data & Metadata (`scripts/fetch_zap_and_meta.py`):** Downloaded `zap_projects.csv` (`9,237,218` B) from `hgx4-8ukb`, Socrata column metadata (`dg92-zbpx`, `hgx4-8ukb`), and searched Socrata catalog for Digital Tax Map datasets.
  - **Updated Tracker Runs 3–5 (`--mode daily`, >= 5 min apart):**
    - Run 3: `08:45:53Z`–`08:49:47Z` (`13` active sources, `2` retired `STALE_SOURCE_URL`s, `121` docs, `49` link checks / `0` broken)
    - Run 4: `08:57:00Z`–`09:00:14Z` (`0` changes detected across `13` sources and `121` docs)
    - Run 5: `09:05:41Z`–`09:08:46Z` (`0` changes detected across `13` sources and `121` docs)
  - **Dataset Profiling (`scripts/profile_datasets.py`):** `City_Record_Online.csv` (`52.14s`), `zap_projects.csv` (`1.49s`), `zap_projectbbls.csv` (`2.04s`), `pluto_26v3.csv` (`88.78s`).
  - **Cross-Checks & Hypothesis Tests:** `task2_cpc_pdfs_and_ulurp.py`, `extract_2027_calendar_cadence.py`, `task3d_date_validation.py`, `crosscheck_bbl_pluto.py`, `crosscheck_city_record.py`, `test_5a..5f`, `generate_qa_and_summary.py`, `build_chart_data_and_metrics.py`, `verify_numbers.py`.

---

## 3. Sources Checked (Latest Run: Run 5, `outputs/source_checks.csv` & `outputs/retired_source_checks.csv`)
| ID | Agency | URL | HTTP | Official | Doc Links | Dated Docs | Newest Doc Date | Verified |
|---|---|---|---:|:---:|---:|---:|---|:---:|
| `cpc_meetings` | NYC DCP | `https://www.nyc.gov/site/planning/about/commission-meetings.page` | 200 | yes | 0 *(JS-only)* | 0 | — | yes |
| `cpc_calendar_v2` | NYC DCP | `https://www.nyc.gov/content/planning/pages/calendar` | 200 | yes | 0 *(JS-only)* | 0 | — | yes |
| `cpc_2026_archive` | NYC DCP | `https://www.nyc.gov/content/planning/pages/commission/2026-calendar-archive` | 200 | yes | 0 *(JS-only)* | 0 | — | yes |
| `dcp_calendar_json` | NYC DCP | `https://www.nyc.gov/assets/planning/json/content/calendar/calendar.json` | 200 | yes | 97 | 97 | `2026-12-16` | yes |
| `bsa_index` | NYC BSA | `https://www.nyc.gov/site/bsa/index.page` | 200 | yes | 1 | 1 | `2026-06-23` | yes |
| `bsa_upcoming` | NYC BSA | `https://www.nyc.gov/site/bsa/public-hearings/upcoming-hearing-info.page` | 200 | yes | 4 | 3 | `2026-12-14` | yes |
| `dcas_city_record` | NYC DCAS | `https://www.nyc.gov/site/dcas/about/city-record.page` | 200 | yes | 0 | 0 | — | yes |
| `crol_portal` | NYC DCAS | `https://a856-cityrecord.nyc.gov/` | 200 | yes | 1 | 0 | — | yes |
| `dcp_zap_download` | NYC DCP | `https://www.nyc.gov/site/planning/data-maps/open-data/dwn-zap.page` | 200 | yes | 0 *(JS-only)* | 0 | — | yes |
| `dcp_pluto_download` | NYC DCP | `https://www.nyc.gov/site/planning/data-maps/open-data/dwn-pluto-mappluto.page` | 200 | yes | 0 *(JS-only)* | 0 | — | yes |
| `lpc_hearings` | NYC LPC | `https://www.nyc.gov/site/lpc/hearings/hearings.page` | 200 | yes | 8 | 1 | `2026-12-15` | yes |
| `bk_cb1` | Brooklyn CB1 | `https://www.nyc.gov/site/brooklyncb1/index.page` | 200 | yes | 10 | 4 | `2026-09-22` | yes |
| `qn_cb1` | Queens CB1 | `https://www.nyc.gov/site/queenscb1/index.page` | 200 | yes | 0 | 0 | — | yes |

**Retired Sources (`retired_sources.csv` -> `STALE_SOURCE_URL`):** `cpc_calendar_legacy` (`https://www.nyc.gov/site/planning/about/calendar.page`, HTTP `404`), `bsa_upcoming_legacy` (`https://www.nyc.gov/site/bsa/public-hearings/upcoming-hearings.page`, HTTP `404`).  
**Document Link Health (`outputs/doc_link_checks.csv`):** `49 / 49` checked links returned `HTTP 200` via `HEAD` (`0` `BROKEN_DOCUMENT_LINK`).

---

## 4. Key Numbers (`outputs/run_summary.json`)
- **Sources & Catalog:** `13` active sources (`13` HTTP 200, `5` JS-only) + `2` retired `STALE_SOURCE_URL`s; `121` unique documents (`106` `day`-precision, `5` `year`-only with `doc_date=""`, `10` `none`); `30`-doc date validation accuracy: **`27 / 30` (`90.0%`)**.
- **Flags (`19` total: `10` high, `7` medium, `2` low):** `JS_ONLY_SOURCE`: `5`, `STALE_SOURCE_URL`: `2`, plus `1` each for `UNMATCHED_ULURP_NUMBER`, `DATE_ORDER_INVERSION`, `SENTINEL_OR_FUTURE_DUEDATE`, `MISSING_HEARING_METADATA`, `AGENCY_NAME_FRAGMENTATION`, `SCHEMA_TYPO_AND_EMPTY_COLS`, `FLOAT_FORMATTED_BBL_ID`, `EMPTY_COLUMNS_AND_ZERO_LOTAREA`, `UNMATCHED_BBL_IN_PLUTO`, `INCONSISTENT_VALIDATED_FLAG`, `DUPLICATE_PROJECT_BBL_AND_EXACT_DUPS`, `UNPADDED_BLOCK_LOT_FIELDS`.
- **Cross-Check Match Rates:**
  - **ULURP (36 confirmed 2024–2026 CPC PDFs) vs `zap_projects.csv`:** `172 / 598` (`28.7625%`) exact match (`1,636` mentions, `0` image-only PDFs); `512 / 598` (`85.6187%`) when matching prefix-stripped core+suffix (`340` `format_difference_prefix_mismatch` + `82` `project_not_in_zap` + `4` `different_suffix`).
  - **ZAP BBL vs PLUTO `26v3`:** `119,190 / 136,006` (`87.6358%`) all rows; `119,190 / 134,853` (`88.3851%`) valid 10-digit; `88,893 / 101,579` (`87.5112%`) unique valid BBLs; `81,826 / 84,943` (`96.3305%`) `validated=True` vs `37,364 / 51,063` (`73.1724%`) `validated=False/Empty`.
  - **Cadence Measurements:** CPC confirmed 2024–2026 (`68` meetings): `min=14d, median=14.0d, mean=16.09d, max=35d`; BSA 2027 (`42` dates): `min=1d, median=1.0d, mean=8.22d, max=34d`; LPC 2027 (`41` dates): `min=1d, median=7.0d, mean=8.57d, max=28d`; City Record (`161` months): CPC `2.96/mo` (`median=3.0`), BSA `2.49/mo` (`median=2.0`).

---

## 5. Top 10 Findings & Hypothesis Verdicts (With Evidence)
1. **City Record `StartDate > EndDate` — CONFIRMED (`outputs/test_5a_cityrecord_dates.json`):** `983,098 / 1,122,889` (`87.55%`) inverted; `983,223 / 983,223` (`100.0%`) `Changes in Personnel` rows match `Effective Date:` to `EndDate` verbatim (contradicting Socrata `dg92-zbpx`'s `EndDate` definition), and `274,604` (`24.46%`) are `01/01`.
2. **PLUTO float-formatted BBLs (`outputs/crosscheck_bbl_pluto_summary.json`):** `858,312 / 858,312` (`100%`) `bbl` and `101,180` `appbbl` values store `.00000000`.
3. **Unmatched ZAP BBLs — PARTLY EXPLAINED (`outputs/test_5b_unmatched_bbls.json`):** `6,163 / 16,816` (`36.65%`) explained by condo/unit lots (`4,995`), empty BBLs (`1,153`), PLUTO removed records (`12`), and sub/air lots (`3`); `9,989 / 10,653` (`93.77%`) of the remainder share an active PLUTO `26v3` block (`9,949` pre-2018 projects).
4. **ULURP prefix omission in ZAP (`outputs/crosscheck_ulurp_zap_summary.json`):** `340 / 426` unmatched CPC ULURPs (`56.86%` of `598`) exist in `zap_projects.csv` without the leading `C` (e.g. `C180070MMK` vs `180070MMK`).
5. **ZAP `validated` contradictions — PARTLY EXPLAINED (`outputs/test_5d_zap_contradictions.json`):** `49,068 / 49,068` empty-`validated` and `1,131 / 1,132` `False`-with-BBL rows cluster in `2018` LUCATS migration; `161 / 290` `True`-with-empty-BBL rows come from 3 bulk BID/property projects (`2024Q0254`, `P1986K0855`, `2021M0260`).
6. **City Record missing weekdays — CONFIRMED (`outputs/test_5c_holidays.json`):** `79 / 79` (`100.0%`) missing weekdays in `2020–2026` are US Federal (`72`) or NY State (`7`) holidays (`0` non-holidays).
7. **DCP JS-only pages & WAF block — BLOCKED in headless Chromium (`outputs/test_5e_playwright_dcp.json`):** `5/5` DCP HTML pages returned `HTTP 403 Access Denied` in headless Chromium, while `6/6` official DCP backend JSON/content-api feeds returned `HTTP 200` (`calendar.json` = `142` items, `disposition-sheets.json` = `2,114` items).
8. **City Record `AgencyName` fragmentation — CONFIRMED (`outputs/test_5f_agency_norm.json`):** `313` raw strings collapse into `262` agencies (`-51`, `16.29%`) across `47` multi-variant groups.
9. **City Record hearings missing metadata (`outputs/crosscheck_cityrecord_details.json`):** `2,068 / 9,147` (`22.61%`) lack `EventDate`; `7,840` (`85.71%`) lack `DocumentLinks`.
10. **City Record sentinel `DueDate`s & ZAP duplicates (`outputs/profile_zap_bbl.json`):** `97` `DueDate > 2030` (`9999`/`2999`/`2099`); `17` exact duplicate ZAP BBL rows and `8,181` dup `(project_id, bbl)` pairs.

---

## 6. Failures, Blockers, and Limitations
- **BLOCKED — Headless Chromium on DCP HTML Pages (`HTTP 403 Access Denied`):** `www.nyc.gov` Akamai WAF blocks Playwright Chromium on all 5 JS-only DCP HTML URLs. **Manual step for user:** Open the 5 URLs (`commission-meetings.page`, `/content/planning/pages/calendar`, `2026-calendar-archive`, `dwn-zap.page`, `dwn-pluto-mappluto.page`) in a standard desktop browser to visually verify rendered HTML. (Programmatic ingestion already works cleanly via DCP's official `calendar.json` and `disposition-sheets.json` feeds.)
- **Remaining Unexplained BBLs (`10,653 / 16,816`, `63.35%`):** `9,989 / 10,653` share an active PLUTO `26v3` block and `9,949` are pre-2018 projects, indicating lot mergers/renumberings before `26v3`; resolving each lot requires historical DOF Digital Tax Map archives.
- **Intra-Day Tracker Runs:** Runs 3–5 executed ~5–7 minutes apart (`0` live `nyc.gov` diffs); historical meeting cadence (`14.0d` CPC, `1.0d`/`8.22d` BSA, `7.0d` LPC) establishes real agency update schedules.

---

## 7. File Index (`outputs/` & Key Repo Files)
- `outputs/HANDOFF.md`, `outputs/REPORT_INPUTS.md`, `outputs/CHANGELOG.md`, `outputs/qa_report_2026-12-11.md`, `outputs/findings.md`, `outputs/methods.md`, `outputs/run_log.txt`
- `outputs/run_summary.json`, `outputs/verification_result.json`, `outputs/flags.csv`, `outputs/catalog.csv`, `outputs/source_checks.csv`, `outputs/retired_source_checks.csv`, `outputs/doc_link_checks.csv`, `outputs/source_probe.csv`, `outputs/tracker_flags.json`, `outputs/last_tracker_run.json`
- `outputs/profile_overview.json`, `outputs/profile_{city_record,zap_projects,zap_bbl,pluto}.json`, `outputs/sample_{city_record,zap_projects,zap_bbl,pluto}.csv`
- `outputs/crosscheck_ulurp_zap.csv`, `outputs/crosscheck_ulurp_zap_summary.json`, `outputs/cpc_pdf_head_checks.json`, `outputs/dcp_calendar.json`, `outputs/dcp_disposition_sheets.json`
- `outputs/crosscheck_bbl_pluto.csv`, `outputs/crosscheck_bbl_pluto_summary.json`, `outputs/extra_anomalies.json`
- `outputs/crosscheck_cityrecord_summary.csv`, `outputs/crosscheck_cityrecord_details.json`, `outputs/cityrecord_cpc_bsa_hearings_monthly.csv`, `outputs/cityrecord_agency_normalization_map.csv`, `outputs/missing_weekdays_classified.csv`
- `outputs/test_5a_cityrecord_dates.json`, `outputs/test_5b_unmatched_bbls.json`, `outputs/test_5c_holidays.json`, `outputs/test_5d_zap_contradictions.json`, `outputs/test_5e_playwright_dcp.json`, `outputs/test_5f_agency_norm.json`, `outputs/task3d_date_validation.json`
- `outputs/socrata_dg92_zbpx_meta.json`, `outputs/socrata_hgx4_8ukb_meta.json`, `outputs/socrata_catalog_*.json`
- `outputs/charts/*.csv` (`10` CSVs: `flags_by_type`, `source_status`, `crosscheck_match_rates`, `cityrecord_notices_by_month`, `null_rates_top10`, `ulurp_match_result`, `unmatched_bbl_causes`, `holiday_classification`, `startdate_vs_enddate_by_section`, `meeting_interval_distribution`)
- `.github/workflows/tracker_daily.yml`, `tracker.py`, `sources.csv`, `retired_sources.csv`, `requirements.txt`, `README.md`, `.gitignore`, `scripts/`

---

## 8. Suggested Resume Bullets
- Built a `robots.txt`-compliant NYC public-records monitoring and QA pipeline tracking `13` active and `2` retired `nyc.gov` endpoints across `5` SQLite runs (`49/49` live doc links verified, `0` broken, `121` documents cataloged at `27/30 [90.0%]` date-parsing accuracy) (`outputs/run_summary.json`, `outputs/task3d_date_validation.json`).
- Engineered chunked Python/pandas streaming (`50,000`-row chunks) across `1,122,889` City Record notices, `858,312` PLUTO tax lots, `136,006` ZAP BBLs, and `33,014` ZAP projects (`outputs/profile_*.json`).
- Extracted `1,636` ULURP mentions (`598` unique) from `36` confirmed 2024–2026 CPC agenda PDFs via `pdfplumber`, uncovering that ZAP omits the leading `C` prefix on `340/598` (`56.86%`) applications (`172/598` [`28.7625%`] exact match vs `512/598` [`85.6187%`] prefix-normalized) (`outputs/crosscheck_ulurp_zap_summary.json`).
- Tested and quantified root causes across `16,816` unmatched ZAP BBLs (`36.65%` [`6,163`] explained via Socrata Digital Tax Map condo/air/sub lots & `PLUTOChangeFile26v3`), `983,223/983,223` (`100%`) City Record personnel `Effective Date` inversions, `79/79` (`100%`) holiday weekday gaps, and `313 -> 262` agency name normalization (`outputs/test_5a..5f*.json`).
