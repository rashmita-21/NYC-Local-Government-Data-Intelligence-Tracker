# Data Quality, Source Validation & Hypothesis Test Findings

Every finding and verdict below comes directly from executed scripts in `scripts/` and outputs in `outputs/`.

---

## Hypothesis Test Verdicts (Tasks 5a–5f)

1. **5a — City Record `StartDate > EndDate` (`outputs/test_5a_cityrecord_dates.json`):**  
   **CONFIRMED.** Official Socrata `dg92-zbpx` metadata defines `EndDate` as *"The last date on which the notice appears in the paper publication"*, yet in `Changes in Personnel` (`983,223` rows), `983,223 / 983,223` (`100.0%`) match the `"Effective Date:"` embedded inside `AdditionalDescription1` verbatim. Consequently, `983,096 / 983,223` (`99.9871%`) of personnel rows have `StartDate > EndDate` (median gap `25.0` days, mean `108.16`, max `9,624`) and `274,604 / 983,223` (`27.929%`) carry `01/01` of a year (`0.0%` in every other section), vs only `2 / 139,666` (`0.0014%`) inverted rows across the other 8 sections.
2. **5b — `16,816` Unmatched ZAP BBL Rows (`15,663` non-empty) (`outputs/test_5b_unmatched_bbls.json`):**  
   **PARTLY EXPLAINED.** Joining against `PLUTOChangeFile26v3/pluto_removed_records.csv`, NYC Open Data Socrata Digital Tax Map tables (`p8u6-a6it` Condominiums, `eguu-7ie3` Condo Units, `ag5u-vnw2` Subterranean Lots, `mdja-si6a` Air Lots), and `zap_projects.csv` explains **`6,163 / 16,816` (`36.65%`)** of unmatched rows: `4,995` (`29.70%`) condo unit/billing lots (`1000–6999`, `75xx`, or DTM condo tables), `1,153` (`6.86%`) empty/invalid ZAP BBLs, `12` (`0.07%`) PLUTO `26v3` removed/merged records, and `3` (`0.02%`) subterranean/air lots. On the remaining **`10,653 / 16,816` (`63.35%`)** unexplained rows, follow-up testing proves **`9,989 / 10,653` (`93.77%`)** share an active tax block in PLUTO `26v3` (lot-level renumbering/merger prior to `26v3`) and **`9,949 / 10,653` (`93.39%`)** belong to pre-2018 projects.
3. **5c — `79` Missing Weekdays in City Record `2020–2026` (`outputs/test_5c_holidays.json`):**  
   **CONFIRMED.** Using `holidays` (`US` and `US-NY`), **`79 / 79` (`100.0%`)** missing weekdays are official holidays: `72` (`91.14%`) US Federal holidays and `7` (`8.86%`) NY State holidays (e.g., Lincoln's Birthday / Election Day), with **`0` (`0.0%`)** non-holiday publication gaps.
4. **5d — ZAP `validated` Flag Contradictions (`outputs/test_5d_zap_contradictions.json`):**  
   **PARTLY EXPLAINED.** Joining against `zap_projects.csv`: (a) **`49,068 / 49,068` (`100.0%`)** empty-`validated` rows with BBLs have `validated_date` in `2018` (`49,064` with empty `app_filed_date`, reflecting legacy LUCATS migration); (b) **`1,131 / 1,132` (`99.91%`)** `validated=False` rows with BBLs also cluster in `2018` (`1,122` empty `app_filed_date`, `1,015` `Complete`); (c) **`289 / 290`** `validated=True` rows with empty BBL exist in `zap_projects.csv` (`196` `Other Public Agency`, `55` `Private`, `38` `DCP`) and `161 / 290` (`55.52%`) belong to just 3 bulk multi-parcel projects (`2024Q0254` Long Island City BID Expansion [`73`], `P1986K0855` City Property Disposition [`62`], `2021M0260` Flatiron BID Expansion [`26`]) where `unverified_block`/`lot` exist (`290/290`) but BBL lookup failed.
5. **5e — JS-Only DCP Pages (`outputs/test_5e_playwright_dcp.json`):**  
   **REJECTED / BLOCKED in headless Chromium (`5/5` HTTP 403 `Access Denied` from `nyc.gov` Akamai WAF); PARTLY EXPLAINED via official DCP backend feeds:** all `6/6` backend API/JSON endpoints referenced by `content-loader.js` and `calendar.js` return `HTTP 200` with live content (`calendar.json` = `142` events, `disposition-sheets.json` = `2,114` items, `participate-and-comment` = `36,266` bytes). Manual browser check is required to view the HTML pages past WAF.
6. **5f — City Record Agency Name Fragmentation (`outputs/test_5f_agency_norm.json`):**  
   **CONFIRMED.** Normalizing casing, punctuation, and standard NYC agency abbreviations collapses **`313` raw `AgencyName` strings into `262` normalized agencies** (`-51` redundant variants, `16.29%` reduction) across `47` multi-variant groups.

---

## Top Data Quality Findings

### High Severity
1. **City Record `StartDate > EndDate` in 87.55% of rows (`QA-CR-001`):** `983,098 / 1,122,889` rows (e.g., `RequestID=338008` `01/26/2018` > `01/01/2018`, `540677` `10/16/2020` > `01/01/2020`). *Fix:* Publish separate `PublicationDate` and `EffectiveDate` columns.
2. **PLUTO `bbl` & `appbbl` stored as float strings (`QA-PLUTO-001`):** `858,312 / 858,312` (`100%`) `bbl` values and `101,180` `appbbl` values carry `.00000000` (e.g., `4087790057.00000000`, `3061820072.00000000`). *Fix:* Export BBLs as fixed 10-character strings.
3. **Unmatched ZAP BBLs in PLUTO `26v3` (`QA-ZAP-001`):** `16,816 / 136,006` (`12.3642%`) rows do not match PLUTO `26v3` (e.g., `2025K0324|3009670001`, `2026M0366|1014467502`), `36.65%` explained by condo/unit, empty, removed, and air/sub lots. *Fix:* Join ZAP to DOF Digital Tax Map condo/historical lot crosswalks.
4. **ZAP `validated` flag contradictions (`QA-ZAP-002`):** `290` `validated=True` with empty BBL (e.g., `2026R0166`, `2018M0375`), `49,068` empty flags (`2018`), `1,132` `validated=False` with BBL. *Fix:* Enforce write-time validation constraints and backfill 2018 LUCATS flags.
5. **City Record hearings missing `EventDate` & `DocumentLinks` (`QA-CR-003`):** Out of `9,147` `Public Hearings and Meetings` rows, `2,068` (`22.61%`) lack `EventDate` and `7,840` (`85.71%`) lack `DocumentLinks` (e.g., `RequestID=20131024110`, `20160526105`). *Fix:* Require `EventDate` and notice links at intake.
6. **DCP HTML pages are JS-only shells & WAF-blocked in headless Chromium (`TRK-*-JSONLY`):** `5` DCP URLs expose `0` static links (and `HTTP 403` in headless Chromium). *Fix:* Monitor DCP's official `calendar.json` (`97` docs) and `disposition-sheets.json` feeds directly.

### Medium Severity
7. **ULURP prefix omission in ZAP Project Data (`QA-ULURP-001`):** Out of `598` unique ULURP numbers extracted across `36` confirmed 2024–2026 CPC PDFs, exact match is `172 / 598` (`28.7625%`) because **`340 / 426` unmatched numbers (`56.86%` of all `598`)** exist in `zap_projects.csv` without the leading `C` prefix (e.g., `C180070MMK` vs `180070MMK` in `P2015K0533`; `C200099MMX` vs `200099MMX` in `2018X0397`); `82` are `project_not_in_zap` and `4` have `different_suffix`. *Fix:* Normalize ULURP IDs by preserving/backfilling the `C` prefix in ZAP exports.
8. **Retired `nyc.gov` URLs (`STALE_SOURCE_URL`):** `2` legacy URLs (`cpc_calendar_legacy`, `bsa_upcoming_legacy`) return `HTTP 404` (moved to `retired_sources.csv`), whereas `0 / 49` document links on live pages were broken (`BROKEN_DOCUMENT_LINK = 0`). *Fix:* Configure 301 redirects from retired `/site/` URLs.
9. **City Record agency fragmentation & sentinel `DueDate`s (`QA-CR-004`, `QA-CR-002`):** `313` agency strings collapse to `262` agencies; `97` rows use `2099`/`2999`/`9999` `DueDate`s (e.g., `RequestID=20210128107` `09/19/9999`, `20150212021` `12/31/2999`). *Fix:* Map to FMS agency codes and replace sentinel dates with `NULL`.
10. **ZAP BBL duplicates & unpadded block/lot (`QA-ZAP-003`, `QA-ZAP-004`):** `17` exact duplicates (e.g., `2022M0219|<EMPTY>`, `2025Q0444|4158210046`), `8,181` dup `(project_id, bbl)` pairs, `40,112` `validated_block` len!=5, `124,113` unpadded `unverified_block`. *Fix:* Deduplicate and zero-pad block (5) and lot (4).

### Low Severity
11. **Schema typo & 100%-empty columns (`QA-CR-005`, `QA-PLUTO-002`):** `AdditionalDesctription2` typo (`99.9708%` empty), `4` 100%-empty City Record columns (`OtherInfo2/3`, `Printout2/3`), `2` 100%-empty PLUTO columns (`notes`, `spdist3`), and `361` PLUTO lots with `lotarea=0`. *Fix:* Deprecate empty columns and document `lotarea=0` lots.
