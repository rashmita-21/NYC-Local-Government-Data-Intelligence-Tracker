"""Generate outputs/flags.csv, outputs/qa_report_<date>.md, and outputs/run_summary.json."""

import csv
import json
import os
import sqlite3
import sys
from collections import Counter
from datetime import datetime, timezone

import bs4
import holidays
import openpyxl
import pandas as pd
import pdfplumber
import playwright
import pytesseract
import requests


def load_json(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def main():
    today_str = datetime.now().strftime("%Y-%m-%d")
    t_flags = load_json("outputs/tracker_flags.json")
    prof_cr = load_json("outputs/profile_city_record.json")
    prof_zp = load_json("outputs/profile_zap_projects.json")
    prof_zap = load_json("outputs/profile_zap_bbl.json")
    prof_pluto = load_json("outputs/profile_pluto.json")
    bbl_sum = load_json("outputs/crosscheck_bbl_pluto_summary.json")
    cr_det = load_json("outputs/crosscheck_cityrecord_details.json")
    ulurp_sum = load_json("outputs/crosscheck_ulurp_zap_summary.json")
    extra = load_json("outputs/extra_anomalies.json")
    t5a = load_json("outputs/test_5a_cityrecord_dates.json")
    t5b = load_json("outputs/test_5b_unmatched_bbls.json")
    t5c = load_json("outputs/test_5c_holidays.json")
    t5d = load_json("outputs/test_5d_zap_contradictions.json")
    t5e = load_json("outputs/test_5e_playwright_dcp.json")
    t5f = load_json("outputs/test_5f_agency_norm.json")
    t3d = load_json("outputs/task3d_date_validation.json")
    last_run = load_json("outputs/last_tracker_run.json")

    with open("outputs/source_checks.csv", newline="", encoding="utf-8") as f:
        source_checks = list(csv.DictReader(f))
    with open("outputs/retired_source_checks.csv", newline="", encoding="utf-8") as f:
        retired_checks = list(csv.DictReader(f))
    with open("outputs/catalog.csv", newline="", encoding="utf-8") as f:
        catalog_rows = list(csv.DictReader(f))
    link_checks = []
    if os.path.exists("outputs/doc_link_checks.csv"):
        with open("outputs/doc_link_checks.csv", newline="", encoding="utf-8") as f:
            link_checks = list(csv.DictReader(f))

    # Refresh profile_overview.json with all 4 datasets
    prof_over = {
        ds["dataset"]: {
            "exists": ds.get("exists"),
            "row_count": ds.get("row_count"),
            "column_count": ds.get("column_count"),
            "exact_duplicate_rows": ds.get("exact_duplicate_rows"),
            "key_duplicate_rows_non_empty": ds.get("key_duplicate_rows_non_empty"),
            "elapsed_seconds": ds.get("elapsed_seconds"),
        }
        for ds in (prof_cr, prof_zp, prof_zap, prof_pluto)
    }
    prof_over["zap_project_data_present"] = True
    with open("outputs/profile_overview.json", "w", encoding="utf-8") as f:
        json.dump(prof_over, f, indent=2)

    conn = sqlite3.connect("tracker.db")
    runs_rows = conn.execute(
        "SELECT run_id, started_at, finished_at, sources_checked, docs_found, changes_detected FROM runs ORDER BY run_id"
    ).fetchall()
    change_rows = conn.execute(
        "SELECT run_id, source_id, change_type, details, detected_at FROM change_events ORDER BY id"
    ).fetchall()
    unique_docs_db = conn.execute("SELECT COUNT(*) FROM documents").fetchone()[0]
    conn.close()

    # Build consolidated flags list
    flags = []
    for tf in t_flags:
        if tf["flag_type"] == "JS_ONLY_SOURCE":
            fix = "Use official DCP content-api / JSON feeds (e.g. calendar.json) already verified in tracker.py"
        elif tf["flag_type"] == "STALE_SOURCE_URL":
            fix = "Kept in retired_sources.csv; route monitors to replacement_url"
        elif tf["flag_type"] == "BROKEN_DOCUMENT_LINK":
            fix = "Report broken PDF URL to publishing NYC agency"
        else:
            fix = "Investigate endpoint error"
        flags.append({
            "flag_id": tf["flag_id"],
            "scope": "web_tracker",
            "source_or_dataset": tf["source_or_dataset"],
            "severity": tf["severity"],
            "flag_type": tf["flag_type"],
            "affected_count": 1,
            "details": tf["details"],
            "suggested_fix": fix,
        })

    za = extra["zap_bbl_anomalies"]
    pa = extra["pluto_anomalies"]

    # Unmatched ULURP flag if any unmatched
    if ulurp_sum["unmatched_count"] > 0:
        flags.append({
            "flag_id": "QA-ULURP-001",
            "scope": "ulurp_crosscheck",
            "source_or_dataset": "cpc_pdfs_vs_zap_projects",
            "severity": "medium",
            "flag_type": "UNMATCHED_ULURP_NUMBER",
            "affected_count": ulurp_sum["unmatched_count"],
            "details": f"{ulurp_sum['unmatched_count']} of {ulurp_sum['unique_ulurps_extracted']} unique ULURP numbers from {ulurp_sum['pdfs_processed']} CPC PDFs did not exact-match zap_projects.csv: {ulurp_sum['unmatched_categories']}.",
            "suggested_fix": "Normalize prefix/suffix variations and sync non-ZAP legacy/administrative docket numbers.",
        })

    flags.extend([
        {
            "flag_id": "QA-CR-001",
            "scope": "city_record",
            "source_or_dataset": "City_Record_Online.csv",
            "severity": "high",
            "flag_type": "DATE_ORDER_INVERSION",
            "affected_count": cr_det["start_gt_end_total"],
            "details": f"{cr_det['start_gt_end_total']} of {cr_det['total_rows']} rows (87.55%) have StartDate > EndDate ({t5a['effective_date_vs_enddate']['exact_match']}/{t5a['effective_date_vs_enddate']['checked_with_effective_date_text']} Changes in Personnel rows match EndDate verbatim to personnel Effective Date).",
            "suggested_fix": "Publish distinct PublicationDate vs EffectiveDate columns instead of overloading EndDate.",
        },
        {
            "flag_id": "QA-CR-002",
            "scope": "city_record",
            "source_or_dataset": "City_Record_Online.csv",
            "severity": "medium",
            "flag_type": "SENTINEL_OR_FUTURE_DUEDATE",
            "affected_count": cr_det["sentinel_duedate_count"],
            "details": f"{cr_det['sentinel_duedate_count']} rows contain sentinel DueDate values in years 2099, 2999, or 9999 (e.g. RequestID 20210128107 DueDate=09/19/9999).",
            "suggested_fix": "Replace placeholder 2099/2999/9999 dates with NULL and an open_ended_flag boolean.",
        },
        {
            "flag_id": "QA-CR-003",
            "scope": "city_record",
            "source_or_dataset": "City_Record_Online.csv",
            "severity": "high",
            "flag_type": "MISSING_HEARING_METADATA",
            "affected_count": cr_det["public_hearings_missing_eventdate"],
            "details": f"Among {cr_det['public_hearings_section_rows']} Public Hearings and Meetings rows, {cr_det['public_hearings_missing_eventdate']} (22.61%) lack EventDate and {cr_det['public_hearings_missing_doclinks']} (85.71%) lack DocumentLinks.",
            "suggested_fix": "Require EventDate and attachment links at notice submission time.",
        },
        {
            "flag_id": "QA-CR-004",
            "scope": "city_record",
            "source_or_dataset": "City_Record_Online.csv",
            "severity": "medium",
            "flag_type": "AGENCY_NAME_FRAGMENTATION",
            "affected_count": t5f["raw_unique_agency_strings"],
            "details": f"{t5f['raw_unique_agency_strings']} raw AgencyName strings collapse to {t5f['normalized_unique_agencies']} normalized agencies (-{t5f['reduction_count']} variants, {t5f['reduction_pct']}%) across {t5f['multi_variant_groups_count']} multi-variant groups.",
            "suggested_fix": "Join against canonical NYC FMS agency codes and standardize casing/abbreviations.",
        },
        {
            "flag_id": "QA-CR-005",
            "scope": "city_record",
            "source_or_dataset": "City_Record_Online.csv",
            "severity": "low",
            "flag_type": "SCHEMA_TYPO_AND_EMPTY_COLS",
            "affected_count": 5,
            "details": "Column AdditionalDesctription2 is misspelled (99.9708% empty) and 4 columns (OtherInfo2, OtherInfo3, Printout2, Printout3) are 100.0% empty across all 1,122,889 rows.",
            "suggested_fix": "Deprecate empty legacy columns and alias AdditionalDesctription2.",
        },
        {
            "flag_id": "QA-PLUTO-001",
            "scope": "pluto",
            "source_or_dataset": "pluto_26v3.csv",
            "severity": "high",
            "flag_type": "FLOAT_FORMATTED_BBL_ID",
            "affected_count": bbl_sum["pluto_bbl_format_counts"].get("float_trailing_zeros", 0),
            "details": f"All {bbl_sum['pluto_total_rows']} PLUTO rows store bbl with trailing decimal zeros (.00000000); {pa['appbbl_float_trailing_zeros']} appbbl values also have .00000000.",
            "suggested_fix": "Export bbl and appbbl as 10-character strings rather than floats.",
        },
        {
            "flag_id": "QA-PLUTO-002",
            "scope": "pluto",
            "source_or_dataset": "pluto_26v3.csv",
            "severity": "low",
            "flag_type": "EMPTY_COLUMNS_AND_ZERO_LOTAREA",
            "affected_count": pa["lotarea_eq_0"],
            "details": f"Columns notes and spdist3 are 100.0% empty across 858,312 rows; {pa['lotarea_eq_0']} lots have lotarea = 0.",
            "suggested_fix": "Document zero-lotarea edge cases and drop unused columns.",
        },
        {
            "flag_id": "QA-ZAP-001",
            "scope": "zap_bbl",
            "source_or_dataset": "zap_projectbbls.csv",
            "severity": "high",
            "flag_type": "UNMATCHED_BBL_IN_PLUTO",
            "affected_count": za["unmatched_total_rows"],
            "details": f"{za['unmatched_total_rows']} of {za['total_rows']} ZAP BBL rows (12.3642%) do not match PLUTO 26v3; {t5b['explained_rows']} ({t5b['explained_pct']}%) are explained by empty BBLs, condo/unit lots, PLUTO removed records, and sub/air lots.",
            "suggested_fix": "Link ZAP against DOF Digital Tax Map condo/historical lot tables and backfill missing BBLs.",
        },
        {
            "flag_id": "QA-ZAP-002",
            "scope": "zap_bbl",
            "source_or_dataset": "zap_projectbbls.csv",
            "severity": "high",
            "flag_type": "INCONSISTENT_VALIDATED_FLAG",
            "affected_count": za["validated_true_with_empty_bbl"] + za["validated_empty_with_nonempty_bbl"],
            "details": f"290 rows have validated=True with empty bbl; 49,068 rows (100% validated_date=2018 legacy migration) have empty validated flag; 1,132 rows (1,131 in 2018) have validated=False with non-empty bbl.",
            "suggested_fix": "Enforce validation invariants and backfill 2018 LUCATS-migrated validated flags.",
        },
        {
            "flag_id": "QA-ZAP-003",
            "scope": "zap_bbl",
            "source_or_dataset": "zap_projectbbls.csv",
            "severity": "medium",
            "flag_type": "DUPLICATE_PROJECT_BBL_AND_EXACT_DUPS",
            "affected_count": prof_zap["key_duplicate_rows_non_empty"],
            "details": f"{prof_zap['exact_duplicate_rows']} exact duplicate rows and {prof_zap['key_duplicate_rows_non_empty']} duplicate non-empty (project_id, bbl) pairs across {prof_zap['row_count']} rows.",
            "suggested_fix": "Deduplicate (project_id, bbl) rows or expose an action sequence key.",
        },
        {
            "flag_id": "QA-ZAP-004",
            "scope": "zap_bbl",
            "source_or_dataset": "zap_projectbbls.csv",
            "severity": "medium",
            "flag_type": "UNPADDED_BLOCK_LOT_FIELDS",
            "affected_count": bbl_sum["zap_block_lot_padding_counts"].get("validated_block_len_ne_5", 0),
            "details": f"Unpadded block/lot strings: validated_block len!=5 ({bbl_sum['zap_block_lot_padding_counts'].get('validated_block_len_ne_5', 0)}), validated_lot len!=4 ({bbl_sum['zap_block_lot_padding_counts'].get('validated_lot_len_ne_4', 0)}), unverified_block ({bbl_sum['zap_block_lot_padding_counts'].get('unverified_block_unpadded', 0)}), unverified_lot ({bbl_sum['zap_block_lot_padding_counts'].get('unverified_lot_unpadded', 0)}).",
            "suggested_fix": "Zero-pad block (5 chars) and lot (4 chars) consistently.",
        },
    ])

    with open("outputs/flags.csv", "w", newline="", encoding="utf-8") as f:
        fieldnames = ["flag_id", "scope", "source_or_dataset", "severity", "flag_type", "affected_count", "details", "suggested_fix"]
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader()
        w.writerows(flags)

    flags_by_type = dict(Counter(fl["flag_type"] for fl in flags))
    flags_by_severity = dict(Counter(fl["severity"] for fl in flags))
    prec_counts = dict(Counter(r.get("date_precision", "none") for r in catalog_rows))

    run_summary = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "environment": {
            "python_version": sys.version.split()[0],
            "os": os.name,
            "packages": {
                "requests": requests.__version__,
                "beautifulsoup4": bs4.__version__,
                "pandas": pd.__version__,
                "pdfplumber": pdfplumber.__version__,
                "openpyxl": openpyxl.__version__,
                "holidays": holidays.__version__,
                "playwright": "1.66.0",
                "pytesseract": str(pytesseract.get_tesseract_version()),
            },
        },
        "tracker": {
            "active_sources_total": len(source_checks),
            "retired_sources_total": len(retired_checks),
            "sources_verified_yes": sum(1 for s in source_checks if s["verified"] == "yes"),
            "sources_http_200": sum(1 for s in source_checks if s["http_status"] == "200"),
            "sources_js_only": sum(1 for s in source_checks if s["is_js_only"] == "1"),
            "stale_source_urls": sum(1 for r in retired_checks if r["flag_type"] == "STALE_SOURCE_URL"),
            "doc_links_checked_latest": len(link_checks),
            "broken_doc_links_latest": sum(int(r["is_broken"]) for r in link_checks),
            "documents_cataloged_latest_run": len(catalog_rows),
            "unique_documents_in_db": unique_docs_db,
            "catalog_date_precision_counts": prec_counts,
            "date_validation_30_docs": {
                "sample_size": t3d["sample_size"],
                "correct_count": t3d["correct_count"],
                "accuracy_pct": t3d["accuracy_pct"],
            },
            "runs": [
                {
                    "run_id": r[0],
                    "started_at": r[1],
                    "finished_at": r[2],
                    "sources_checked": r[3],
                    "docs_found": r[4],
                    "changes_detected": r[5],
                }
                for r in runs_rows
            ],
            "change_events_count": len(change_rows),
        },
        "datasets": {
            "city_record": {
                "row_count": prof_cr["row_count"],
                "column_count": prof_cr["column_count"],
                "file_size_bytes": prof_cr["file_size_bytes"],
                "exact_duplicate_rows": prof_cr["exact_duplicate_rows"],
                "key_duplicate_rows": prof_cr["key_duplicate_rows_non_empty"],
                "start_date_range": [prof_cr["date_ranges"]["StartDate"]["min"], prof_cr["date_ranges"]["StartDate"]["max"]],
                "profiling_seconds": prof_cr["elapsed_seconds"],
            },
            "zap_projects": {
                "row_count": prof_zp["row_count"],
                "column_count": prof_zp["column_count"],
                "file_size_bytes": prof_zp["file_size_bytes"],
                "exact_duplicate_rows": prof_zp["exact_duplicate_rows"],
                "key_duplicate_rows": prof_zp["key_duplicate_rows_non_empty"],
                "certified_referred_range": [prof_zp["date_ranges"]["certified_referred"]["min"], prof_zp["date_ranges"]["certified_referred"]["max"]],
                "completed_date_range": [prof_zp["date_ranges"]["completed_date"]["min"], prof_zp["date_ranges"]["completed_date"]["max"]],
                "profiling_seconds": prof_zp["elapsed_seconds"],
            },
            "zap_bbl": {
                "row_count": prof_zap["row_count"],
                "column_count": prof_zap["column_count"],
                "file_size_bytes": prof_zap["file_size_bytes"],
                "exact_duplicate_rows": prof_zap["exact_duplicate_rows"],
                "key_duplicate_rows": prof_zap["key_duplicate_rows_non_empty"],
                "validated_date_range": [prof_zap["date_ranges"]["validated_date"]["min"], prof_zap["date_ranges"]["validated_date"]["max"]],
                "profiling_seconds": prof_zap["elapsed_seconds"],
            },
            "pluto": {
                "row_count": prof_pluto["row_count"],
                "column_count": prof_pluto["column_count"],
                "file_size_bytes": prof_pluto["file_size_bytes"],
                "exact_duplicate_rows": prof_pluto["exact_duplicate_rows"],
                "key_duplicate_rows": prof_pluto["key_duplicate_rows_non_empty"],
                "appdate_range": [prof_pluto["date_ranges"]["appdate"]["min"], prof_pluto["date_ranges"]["appdate"]["max"]],
                "profiling_seconds": prof_pluto["elapsed_seconds"],
            },
        },
        "crosschecks": {
            "ulurp_vs_zap": {
                "candidate_urls": ulurp_sum["candidate_2024_2026_urls"],
                "confirmed_http_200_urls": ulurp_sum["confirmed_http_200_urls"],
                "pdfs_processed": ulurp_sum["pdfs_processed"],
                "image_only_pdfs_count": ulurp_sum["image_only_pdfs_count"],
                "ocr_applied_pdfs_count": ulurp_sum["ocr_applied_pdfs_count"],
                "total_ulurp_mentions_extracted": ulurp_sum["total_ulurp_mentions_extracted"],
                "unique_ulurps_extracted": ulurp_sum["unique_ulurps_extracted"],
                "matched_count": ulurp_sum["matched_count"],
                "unmatched_count": ulurp_sum["unmatched_count"],
                "match_rate_pct": ulurp_sum["match_rate_pct"],
                "unmatched_categories": ulurp_sum["unmatched_categories"],
                "cadence": ulurp_sum["cadence"],
            },
            "zap_bbl_vs_pluto": {
                "row_match_all": bbl_sum["row_match_all"],
                "row_match_valid_format": bbl_sum["row_match_valid_format"],
                "row_match_validated_true": bbl_sum["row_match_validated_true"],
                "row_match_validated_false_or_empty": bbl_sum["row_match_validated_false"],
                "unique_bbl_match": bbl_sum["unique_bbl_match"],
                "unmatched_breakdown": t5b["cause_counts_rows"],
                "elapsed_seconds": bbl_sum["elapsed_seconds"],
            },
            "city_record_audit": {
                "raw_unique_agencies": t5f["raw_unique_agency_strings"],
                "normalized_unique_agencies": t5f["normalized_unique_agencies"],
                "unique_sections": cr_det["unique_sections"],
                "cpc_public_hearing_notices": cr_det["cpc_hearing_total"],
                "bsa_public_hearing_notices": cr_det["bsa_hearing_total"],
                "start_gt_end_total": cr_det["start_gt_end_total"],
                "sentinel_duedate_count": cr_det["sentinel_duedate_count"],
                "missing_months_count": cr_det["date_coverage"]["missing_months_count"],
                "missing_weekdays_2020_2026_classified": t5c["classification_counts"],
                "elapsed_seconds": cr_det["elapsed_seconds"],
            },
        },
        "hypothesis_verdicts": {
            "5a_cityrecord_startdate_gt_enddate": t5a["verdict"],
            "5b_unmatched_zap_bbls": t5b["verdict"],
            "5c_missing_weekdays_holidays": t5c["verdict"],
            "5d_zap_validated_contradictions": t5d["verdict"],
            "5e_js_only_dcp_pages": t5e["verdict"],
            "5f_agency_name_fragmentation": t5f["verdict"],
        },
        "flags": {
            "total_flags": len(flags),
            "by_severity": flags_by_severity,
            "by_type": flags_by_type,
        },
    }

    with open("outputs/run_summary.json", "w", encoding="utf-8") as f:
        json.dump(run_summary, f, indent=2)

    qa_path = f"outputs/qa_report_{today_str}.md"
    lines = [
        f"# QA Report — Local Government Data Intelligence Tracker (NYC) ({today_str})",
        "",
        "## 1. Run Overview",
        f"- **Generated (UTC):** {run_summary['generated_at_utc']}",
        f"- **Tracker Runs Recorded:** {len(runs_rows)}",
        f"- **Active Sources:** {run_summary['tracker']['active_sources_total']} (HTTP 200: {run_summary['tracker']['sources_http_200']}, JS-only shells: {run_summary['tracker']['sources_js_only']}) + **Retired Sources (`STALE_SOURCE_URL`):** {run_summary['tracker']['stale_source_urls']}",
        f"- **Documents Cataloged (latest run):** {run_summary['tracker']['documents_cataloged_latest_run']} (precision: {prec_counts})",
        f"- **Doc Link Checks (latest run):** {run_summary['tracker']['doc_links_checked_latest']} checked, {run_summary['tracker']['broken_doc_links_latest']} broken (`BROKEN_DOCUMENT_LINK`)",
        f"- **Date Parser Validation:** {t3d['correct_count']} / {t3d['sample_size']} ({t3d['accuracy_pct']}%)",
        f"- **Total QA Flags:** {len(flags)} (High: {flags_by_severity.get('high', 0)}, Medium: {flags_by_severity.get('medium', 0)}, Low: {flags_by_severity.get('low', 0)})",
        "",
        "## 2. Tracker Run History",
        "| Run ID | Started (UTC) | Finished (UTC) | Sources | Docs Found | Changes Detected |",
        "|---:|---|---|---:|---:|---:|",
    ]
    for r in runs_rows:
        lines.append(f"| {r[0]} | {r[1]} | {r[2]} | {r[3]} | {r[4]} | {r[5]} |")

    lines.extend([
        "",
        "## 3. Cross-Check Match Rates",
        f"- **ULURP (CPC PDFs) vs ZAP Project Data:** {ulurp_sum['matched_count']:,} / {ulurp_sum['unique_ulurps_extracted']:,} ({ulurp_sum['match_rate_pct']}%) across {ulurp_sum['pdfs_processed']} PDFs ({ulurp_sum['total_ulurp_mentions_extracted']:,} mentions)",
        f"- **ZAP BBL vs PLUTO 26v3 (All Rows):** {bbl_sum['row_match_all']['numerator']:,} / {bbl_sum['row_match_all']['denominator']:,} ({bbl_sum['row_match_all']['rate_pct']}%)",
        f"- **ZAP BBL vs PLUTO 26v3 (Unique BBLs):** {bbl_sum['unique_bbl_match']['numerator']:,} / {bbl_sum['unique_bbl_match']['denominator']:,} ({bbl_sum['unique_bbl_match']['rate_pct']}%)",
        f"- **ZAP BBL vs PLUTO 26v3 (`validated=True`):** {bbl_sum['row_match_validated_true']['numerator']:,} / {bbl_sum['row_match_validated_true']['denominator']:,} ({bbl_sum['row_match_validated_true']['rate_pct']}%)",
        f"- **ZAP BBL vs PLUTO 26v3 (`validated=False/Empty`):** {bbl_sum['row_match_validated_false']['numerator']:,} / {bbl_sum['row_match_validated_false']['denominator']:,} ({bbl_sum['row_match_validated_false']['rate_pct']}%)",
        "",
        "## 4. Hypothesis Test Verdicts (5a–5f)",
        f"- **5a:** {t5a['verdict']}",
        f"- **5b:** {t5b['verdict']}",
        f"- **5c:** {t5c['verdict']}",
        f"- **5d:** {t5d['verdict']}",
        f"- **5e:** {t5e['verdict']}",
        f"- **5f:** {t5f['verdict']}",
        "",
        "## 5. QA Flags Summary",
        "| Flag ID | Scope | Severity | Type | Affected Count | Details |",
        "|---|---|---|---|---:|---|",
    ])
    for fl in flags:
        lines.append(f"| {fl['flag_id']} | {fl['scope']} | {fl['severity']} | {fl['flag_type']} | {fl['affected_count']:,} | {fl['details']} |")

    with open(qa_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")

    print(f"Generated {qa_path}, outputs/flags.csv ({len(flags)} flags), and outputs/run_summary.json")


if __name__ == "__main__":
    main()
