# REPORT_INPUTS — Local Government Data Intelligence Tracker (NYC)

## 1. PROJECT BASICS
**Description:** CLI-only Python pipeline that catalogs official NYC endpoints, monitors changes across timed SQLite-backed runs (`2.5s` delay, `robots.txt`-compliant, `--mode daily`), checks live document links, streams four NYC open CSVs in `50,000`-row chunks (`outputs/methods.md`), extracts ULURP numbers from `36` confirmed 2024–2026 CPC PDFs via `pdfplumber`, and runs deterministic hypothesis tests (`5a–5f`) (`outputs/HANDOFF.md`).  
**Run Dates:** `2026-12-11` (`08:12:09Z`–`09:08:59Z` / `13:33`–`14:40 IST`) (`outputs/run_summary.json`, `outputs/run_log.txt`).  
**Python & Packages (`outputs/run_summary.json`):** Python `3.12.0` (`nt`); `requests==2.34.2`, `beautifulsoup4==4.15.0`, `pandas==3.1.2`, `pdfplumber==0.11.11`, `openpyxl==3.1.5`, `holidays==0.110`, `playwright==1.66.0`, `pytesseract==5.5.0.20241111`.  
**Folder Structure:**
```text
.
├── .github/workflows/tracker_daily.yml  # Daily scheduled CI workflow (not pushed)
├── .venv/                               # Python 3.12.0 venv
├── cache/                               # Cached Socrata DTM CSVs (excluded from outputs/)
├── downloaded_pdfs/ (+ cpc/, validation30/)
├── nyc_pluto_26v3_csv/, zapprojectbbls_20261109csv/, PLUTOChangeFile26v3/
├── outputs/ (+ charts/ with 10 CSVs)
├── scripts/                             # All runnable scripts
└── tracker.py, sources.csv, retired_sources.csv, zap_projects.csv, tracker.db, README.md, requirements.txt, .gitignore
```
**Scripts (`scripts/`):** `tracker.py` (web tracker + link checker), `probe_sources.py` (URL probe), `fetch_zap_and_meta.py` (ZAP download + Socrata metadata), `profile_datasets.py` (chunked profiler), `task2_cpc_pdfs_and_ulurp.py` (68 CPC `HEAD` checks, 36 PDFs, ULURP join + cadence), `extract_2027_calendar_cadence.py` (2027 BSA/LPC colored-cell cadence), `task3d_date_validation.py` (30-PDF date validation), `crosscheck_bbl_pluto.py` (BBL match), `crosscheck_city_record.py` (City Record audit), `audit_extra_anomalies.py` (extra checks), `test_5a..5f*.py` + `finalize_5e_dcp_evidence.py` (6 hypothesis tests), `generate_qa_and_summary.py`, `build_chart_data_and_metrics.py`, `verify_numbers.py` (`16/16` assertions passed).

## 2. SOURCES (`outputs/source_checks.csv`, `outputs/retired_source_checks.csv`, `outputs/charts/source_status.csv`)
| ID | Agency | URL | HTTP | Official | Doc Links | Dated Docs | Newest Date | Verified |
|---|---|---|---:|:---:|---:|---:|---|:---:|
| `cpc_meetings` | NYC DCP | `https://www.nyc.gov/site/planning/about/commission-meetings.page` | 200 | yes | 0 *(JS-only)* | 0 | NOT AVAILABLE | yes |
| `cpc_calendar_v2` | NYC DCP | `https://www.nyc.gov/content/planning/pages/calendar` | 200 | yes | 0 *(JS-only)* | 0 | NOT AVAILABLE | yes |
| `cpc_2026_archive` | NYC DCP | `https://www.nyc.gov/content/planning/pages/commission/2026-calendar-archive` | 200 | yes | 0 *(JS-only)* | 0 | NOT AVAILABLE | yes |
| `dcp_calendar_json` | NYC DCP | `https://www.nyc.gov/assets/planning/json/content/calendar/calendar.json` | 200 | yes | 97 | 97 | `2026-12-16` | yes |
| `bsa_index` | NYC BSA | `https://www.nyc.gov/site/bsa/index.page` | 200 | yes | 1 | 1 | `2026-06-23` | yes |
| `bsa_upcoming` | NYC BSA | `https://www.nyc.gov/site/bsa/public-hearings/upcoming-hearing-info.page` | 200 | yes | 4 | 3 | `2026-12-14` | yes |
| `dcas_city_record` | NYC DCAS | `https://www.nyc.gov/site/dcas/about/city-record.page` | 200 | yes | 0 | 0 | NOT AVAILABLE | yes |
| `crol_portal` | NYC DCAS | `https://a856-cityrecord.nyc.gov/` | 200 | yes | 1 | 0 | NOT AVAILABLE | yes |
| `dcp_zap_download` | NYC DCP | `https://www.nyc.gov/site/planning/data-maps/open-data/dwn-zap.page` | 200 | yes | 0 *(JS-only)* | 0 | NOT AVAILABLE | yes |
| `dcp_pluto_download` | NYC DCP | `https://www.nyc.gov/site/planning/data-maps/open-data/dwn-pluto-mappluto.page` | 200 | yes | 0 *(JS-only)* | 0 | NOT AVAILABLE | yes |
| `lpc_hearings` | NYC LPC | `https://www.nyc.gov/site/lpc/hearings/hearings.page` | 200 | yes | 8 | 1 | `2026-12-15` | yes |
| `bk_cb1` | Brooklyn CB1 | `https://www.nyc.gov/site/brooklyncb1/index.page` | 200 | yes | 10 | 4 | `2026-09-22` | yes |
| `qn_cb1` | Queens CB1 | `https://www.nyc.gov/site/queenscb1/index.page` | 200 | yes | 0 | 0 | NOT AVAILABLE | yes |
| `cpc_calendar_legacy` *(retired)* | NYC DCP | `https://www.nyc.gov/site/planning/about/calendar.page` | 404 | yes | 0 | 0 | NOT AVAILABLE | no |
| `bsa_upcoming_legacy` *(retired)* | NYC BSA | `https://www.nyc.gov/site/bsa/public-hearings/upcoming-hearings.page` | 404 | yes | 0 | 0 | NOT AVAILABLE | no |

**Blocked/JS-Only/Stale:** `5` DCP HTML pages are JS-only (`content-loader.js`) in static HTTP and `HTTP 403 Access Denied` in headless Chromium (`outputs/test_5e_playwright_dcp.json`), mitigated via `dcp_calendar_json`; `2` retired URLs moved to `retired_sources.csv` (`STALE_SOURCE_URL`). `0 / 49` doc links broken (`outputs/doc_link_checks.csv`).

## 3. RUN RESULTS (`outputs/run_summary.json`, `outputs/catalog.csv`, `outputs/flags.csv`)
- **Totals:** `13` active sources + `2` retired `STALE_SOURCE_URL`s; `121` unique docs (`106` `day`, `5` `year` with `doc_date=""`, `10` `none` = `15` without date); `0` broken doc links (`49` checked); `0` duplicate `doc_url`s. Dated docs before vs after: `6` real + `5` fake `YYYY-01-01` (`11/24`) before -> `9` real on original sources (`0` fake) + `97` on `dcp_calendar_json` = `106/121` after; 30-doc validation `27/30 (90.0%)` (`outputs/task3d_date_validation.json`).
- **Flags (`19` total: `10` high, `7` medium, `2` low):** `JS_ONLY_SOURCE` (`5`), `STALE_SOURCE_URL` (`2`), `1` each for `UNMATCHED_ULURP_NUMBER`, `DATE_ORDER_INVERSION`, `SENTINEL_OR_FUTURE_DUEDATE`, `MISSING_HEARING_METADATA`, `AGENCY_NAME_FRAGMENTATION`, `SCHEMA_TYPO_AND_EMPTY_COLS`, `FLOAT_FORMATTED_BBL_ID`, `EMPTY_COLUMNS_AND_ZERO_LOTAREA`, `UNMATCHED_BBL_IN_PLUTO`, `INCONSISTENT_VALIDATED_FLAG`, `DUPLICATE_PROJECT_BBL_AND_EXACT_DUPS`, `UNPADDED_BLOCK_LOT_FIELDS`.
- **Changes Across Runs 1–5 (`tracker.db`):** Runs 1–2 (`24` docs, `0` changes); Runs 3–5 (`13` active sources, `121` docs, `>= 5` min apart: `08:45:53Z`, `08:57:00Z`, `09:05:41Z`), `0` new, `0` missing, `0` changed (`UNCHANGED`).

## 4. DATASET PROFILES (`outputs/profile_*.json`)
- **City Record (`City_Record_Online.csv`, `508,401,745` B):** `1,122,889` rows, `37` cols; `StartDate` `2003-01-02`–`2026-12-10`; `0` dups; top 5 null %: `OtherInfo2` (`100.0%`), `OtherInfo3` (`100.0%`), `Printout2` (`100.0%`), `Printout3` (`100.0%`), `AdditionalDescription3` (`99.9955%`).
- **ZAP Projects (`zap_projects.csv`, `9,237,218` B):** `33,014` rows, `35` cols; `certified_referred` `1970-04-21`–`2026-10-05`, `completed_date` `1976-07-19`–`2026-10-08`; `0` dups (`0` dup `project_id`); top 5 null %: `current_envmilestone` (`98.5642%`), `current_envmilestone_date` (`98.5642%`), `noticed_date` (`98.5037%`), `eas_eis` (`96.9558%`), `approval_date` (`96.9467%`).
- **ZAP BBL (`zap_projectbbls.csv`, `11,652,792` B):** `136,006` rows, `10` cols; `validated_date` `2018-04-10`–`2026-10-30`; `17` exact dups (`8,181` dup `(project_id, bbl)`); top 5 null %: `validated` (`36.0778%`), `unverified_lot` (`3.4771%`), `unverified_block` (`1.5646%`), `bbl` (`0.8478%`), `validated_date` (`0.6353%`).
- **PLUTO (`pluto_26v3.csv`, `435,494,596` B):** `858,312` rows, `99` cols; `appdate` `1984-12-05`–`2026-10-23`; `0` dups; top 5 null %: `notes` (`100.0%`), `spdist3` (`100.0%`), `zonedist4` (`99.9987%`), `mih_opt4` (`99.996%`), `overlay2` (`99.9787%`).

## 5. CROSS-CHECKS (`outputs/crosscheck_*.*`, `outputs/test_5b_unmatched_bbls.json`)
- **ULURP vs ZAP:** Confirmed `68/68` 2024–2026 CPC `cal.pdf`s via `HEAD`; extracted `1,636` mentions (`598` unique) across `36` PDFs (`0` image-only) via `pdfplumber`; joined to `zap_projects.csv`. **Exact match:** `172 / 598` (`28.7625%`) (`512 / 598` [`85.6187%`] prefix-normalized). Unmatched (`426`): `340` `format_difference_prefix_mismatch` (ZAP omits leading `C`), `82` `project_not_in_zap`, `4` `different_suffix`. Top 10 unmatched (`outputs/crosscheck_ulurp_zap.csv`): `C180070MMK`, `C200099MMX`, `C200310ZMK`, `C210340ZMK`, `C210395ZMK` (`not_in_zap`), `C220026ZMK`, `C220080ZMK`, `C220185ZMQ`, `C220305MMQ` (`not_in_zap`), `C220415ZMQ`.
- **BBL vs PLUTO:** Normalized PLUTO `.00000000` (`858,312` BBLs) & matched ZAP BBLs: `119,190 / 136,006` (`87.6358%`) all rows, `88,893 / 101,579` (`87.5112%`) unique, `81,826 / 84,943` (`96.3305%`) `validated=True` vs `37,364 / 51,063` (`73.1724%`) `False/Empty`. Causes (`16,816`): `4,995` (`29.70%`) condo/unit (`p8u6-a6it`/`eguu-7ie3`), `1,153` (`6.86%`) empty, `12` (`0.07%`) `PLUTOChangeFile26v3` removed, `3` (`0.02%`) sub/air (`36.65%` explained), `10,653` (`63.35%`) unexplained (`9,989` in active PLUTO blocks, `9,949` pre-2018). Top 10 unmatched (`crosscheck_bbl_pluto.csv`): `2025K0324|3009670001`, `2026R0166|<EMPTY>`, `2020Q0274|4081640043`, `4081640122`, `4081640015`, `4081640230`, `2021M0362|1010500061`, `2018M0375|<EMPTY>`, `1004740009`, `1004740020`.
- **City Record:** `1,122,889 / 1,122,889` unique `RequestID`s, `313` raw -> `262` normalized agencies, `9` sections, `477` CPC & `401` BSA hearings, `0/288` missing months, `79/79` missing weekdays = holidays (`72` Fed, `7` NY), `983,098` `StartDate > EndDate` (`983,223/983,223` match `Effective Date:`).

## 6. FINDINGS (`outputs/findings.md`, `outputs/flags.csv`)
1. `StartDate > EndDate` (High, `983,098`, ex: `RequestID=338008`, `540677`) — split `EffectiveDate`. 2. PLUTO float BBLs (High, `858,312`, ex: `4087790057.00000000`, `3061820072.00000000`) — export 10-char strings. 3. Unmatched ZAP BBLs (High, `16,816`, ex: `2025K0324|3009670001`, `2026M0366|1014467502`) — DTM crosswalk. 4. ZAP `validated` contradictions (High, `49,358`, ex: `2026R0166`, `2018M0375`) — enforce invariants & backfill 2018 LUCATS flags. 5. City Record hearings missing metadata (High, `2,068` `EventDate` / `7,840` `DocumentLinks`, ex: `20131024110`, `20160526105`) — require fields. 6. JS-only & WAF-blocked DCP HTML pages (High, `5`, ex: `commission-meetings.page`, `calendar`) — use `calendar.json`. 7. ZAP omits `C` ULURP prefix (Medium, `340/598`, ex: `C180070MMK`->`180070MMK`, `C200099MMX`->`200099MMX`) — preserve `C` prefix. 8. Retired 404 URLs (Medium, `2`, ex: `cpc_calendar_legacy`, `bsa_upcoming_legacy`) — 301 redirects. 9. Agency fragmentation & sentinel `DueDate`s (Medium, `313->262`, `97` `DueDate>2030` ex: `20210128107`, `20150212021`) — FMS codes & NULL `DueDate`. 10. ZAP BBL dups & unpadded block/lot (Medium, `17` exact/`8,181` key dups ex: `2022M0219`, `2025Q0444`; `40,112` `validated_block` len!=5) — deduplicate & zero-pad.

## 7. CHART DATA (`./outputs/charts/` — 10 CSVs)
`flags_by_type.csv` (`14` rows), `source_status.csv` (`15` rows), `crosscheck_match_rates.csv` (`6` rows), `cityrecord_notices_by_month.csv` (`161` months), `null_rates_top10.csv` (`10` rows), `ulurp_match_result.csv` (`4` rows), `unmatched_bbl_causes.csv` (`6` rows), `holiday_classification.csv` (`2` rows), `startdate_vs_enddate_by_section.csv` (`9` rows), `meeting_interval_distribution.csv` (`5` series).

## 8. METHOD DEFINITIONS (`outputs/methods.md`)
- **Official:** `nyc.gov` / `cityofnewyork.us` domains. **Complete:** Non-empty %, duplicates, monthly coverage, static/JSON link exposure. **Up to date:** SHA-256 diffs across runs, `day`/`month` parsed dates (`year`-only kept blank via `date_precision`), dataset `min`/`max` dates, historical cadence (`CPC median=14.0d`, `BSA 2027 median=1.0d/mean=8.22d`, `LPC 2027 median=7.0d`).
- **Parsing & Matching Weaknesses:** Date regexes miss dates buried only inside PDF bodies (`2/30` validation misses) or differing publication vs event dates (`1/30`); BBL matching vs single `pluto_26v3` snapshot cannot separate pre-2018 lot mergers (`9,989` in active blocks) without historical DTM maps; ULURP exact match fails on `340` ZAP records omitting leading `C`.

## 9. LIMITATIONS (`outputs/HANDOFF.md`)
- **Does Not Prove:** Genealogical lot history for the `10,653` unexplained pre-2018/merged BBLs; multi-day live web change detection (`0` live diffs across 5 intra-day runs, though cadence is measured via history); legal completeness of City Record agency submissions.
- **Next Steps:** Join `10,653` unexplained BBLs against historical DOF Digital Tax Map archives; manually view the 5 WAF-blocked DCP HTML pages in a desktop browser; normalize ZAP `ulurp_numbers` prefix handling; run `.github/workflows/tracker_daily.yml` daily.

## 10. TIMING AND SCALE (`outputs/run_summary.json`, `outputs/run_log.txt`)
- **Runtimes & Rows:** `tracker.py` Run 1 `71.28s` (`14` src, `24` docs), Run 2 `47.69s`, Run 3 `233.42s` (`13`+`2` src, `121` docs, `49` link checks), Run 4 `194.44s`, Run 5 `185.14s`; `profile_datasets.py`: `144.45s` (`City_Record` `52.14s`/`1,122,889` rows, `zap_projects` `1.49s`/`33,014` rows, `zap_bbl` `2.04s`/`136,006` rows, `pluto` `88.78s`/`858,312` rows); `crosscheck_bbl_pluto.py` `8.5s`; `crosscheck_city_record.py` `20.23s`; remaining script durations `NOT AVAILABLE` (not individually logged).
- **Key Errors in `run_log.txt`:** Initial `ReadTimeoutError` on `2024-09-11cal.pdf` (fixed with `timeout=90` + 3x retry); `HTTP 403 Access Denied` from `nyc.gov` Akamai WAF in Playwright Chromium; `HTTP 404` on 2 retired URLs; `openpyxl` Data Validation `UserWarning`.
