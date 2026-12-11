"""Programmatically verify consistency of all reported numbers across outputs/."""

import csv
import json
import sqlite3
import pandas as pd


def load_json(p):
    with open(p, encoding="utf-8") as f:
        return json.load(f)


def main():
    rs = load_json("outputs/run_summary.json")
    t5a = load_json("outputs/test_5a_cityrecord_dates.json")
    t5b = load_json("outputs/test_5b_unmatched_bbls.json")
    t5c = load_json("outputs/test_5c_holidays.json")
    t5d = load_json("outputs/test_5d_zap_contradictions.json")
    t5f = load_json("outputs/test_5f_agency_norm.json")
    t3d = load_json("outputs/task3d_date_validation.json")
    ul = load_json("outputs/crosscheck_ulurp_zap_summary.json")
    bbl = load_json("outputs/crosscheck_bbl_pluto_summary.json")

    checks = []

    def assert_eq(name, a, b):
        ok = (a == b)
        checks.append((name, ok, a, b))
        if not ok:
            raise AssertionError(f"Mismatch for {name}: {a} != {b}")

    # 1. Tracker counts vs DB & CSVs
    conn = sqlite3.connect("tracker.db")
    db_runs = conn.execute("SELECT COUNT(*) FROM runs").fetchone()[0]
    db_docs = conn.execute("SELECT COUNT(*) FROM documents").fetchone()[0]
    conn.close()
    assert_eq("tracker_runs_count", len(rs["tracker"]["runs"]), db_runs)
    assert_eq("tracker_unique_docs_db", rs["tracker"]["unique_documents_in_db"], db_docs)

    cat_df = pd.read_csv("outputs/catalog.csv", dtype=str, keep_default_na=False)
    assert_eq("catalog_rows", len(cat_df), rs["tracker"]["documents_cataloged_latest_run"])
    assert_eq("catalog_no_fake_jan1_year_only", int(((cat_df["date_precision"] == "year") & (cat_df["doc_date"] != "")).sum()), 0)

    # 2. Flags consistency
    flags_df = pd.read_csv("outputs/flags.csv")
    assert_eq("flags_total", len(flags_df), rs["flags"]["total_flags"])
    fbt_df = pd.read_csv("outputs/charts/flags_by_type.csv")
    assert_eq("flags_by_type_sum", int(fbt_df["count"].sum()), len(flags_df))

    # 3. ULURP crosscheck consistency
    ul_df = pd.read_csv("outputs/crosscheck_ulurp_zap.csv", dtype=str, keep_default_na=False)
    assert_eq("ulurp_unique_rows", len(ul_df), ul["unique_ulurps_extracted"])
    assert_eq("ulurp_matched", int((ul_df["match_status"] == "MATCHED").sum()), ul["matched_count"])
    assert_eq("ulurp_unmatched", int((ul_df["match_status"] == "UNMATCHED").sum()), ul["unmatched_count"])
    assert_eq("ulurp_unmatched_categorized", int((ul_df["mismatch_category"] != "").sum()), ul["unmatched_count"])

    # 4. BBL vs PLUTO consistency
    assert_eq("bbl_explained_plus_unexplained", t5b["explained_rows"] + t5b["unexplained_rows"], t5b["total_unmatched_rows"])
    assert_eq("bbl_total_unmatched", t5b["total_unmatched_rows"], bbl["row_match_all"]["denominator"] - bbl["row_match_all"]["numerator"])

    # 5. Task 5a, 5c, 5f, 3d
    assert_eq("5a_effective_match", t5a["effective_date_vs_enddate"]["exact_match"], 983223)
    assert_eq("5c_holidays_total", sum(t5c["classification_counts"].values()), 79)
    assert_eq("5f_raw_agencies", t5f["raw_unique_agency_strings"], 313)
    assert_eq("3d_sample_size", t3d["sample_size"], 30)

    out = {"total_assertions": len(checks), "all_passed": True, "checks": [{"name": c[0], "passed": c[1], "val_a": c[2], "val_b": c[3]} for c in checks]}
    with open("outputs/verification_result.json", "w", encoding="utf-8") as f:
        json.dump(out, f, indent=2)
    print(f"VERIFICATION PASSED: {len(checks)}/{len(checks)} assertions matched exactly.")


if __name__ == "__main__":
    main()
