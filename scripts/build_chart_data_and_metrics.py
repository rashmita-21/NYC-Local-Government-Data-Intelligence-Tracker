"""Regenerate core CSVs in ./outputs/charts/ from latest outputs."""

import csv
import json
import os
from collections import Counter, defaultdict
import pandas as pd


def load_json(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def main():
    os.makedirs("outputs/charts", exist_ok=True)
    bbl_sum = load_json("outputs/crosscheck_bbl_pluto_summary.json")
    ulurp_sum = load_json("outputs/crosscheck_ulurp_zap_summary.json")
    prof_cr = load_json("outputs/profile_city_record.json")
    prof_zp = load_json("outputs/profile_zap_projects.json")
    prof_zap = load_json("outputs/profile_zap_bbl.json")
    prof_pluto = load_json("outputs/profile_pluto.json")

    with open("outputs/source_checks.csv", newline="", encoding="utf-8") as f:
        source_checks = list(csv.DictReader(f))
    with open("outputs/retired_source_checks.csv", newline="", encoding="utf-8") as f:
        retired_checks = list(csv.DictReader(f))
    with open("outputs/flags.csv", newline="", encoding="utf-8") as f:
        flags = list(csv.DictReader(f))

    # 1. flags_by_type.csv
    flag_type_counts = Counter(fl["flag_type"] for fl in flags)
    flag_type_sevs = defaultdict(set)
    for fl in flags:
        flag_type_sevs[fl["flag_type"]].add(fl["severity"])
    f_rows = [
        {"flag_type": ft, "severity": "/".join(sorted(flag_type_sevs[ft])), "count": cnt}
        for ft, cnt in flag_type_counts.most_common()
    ]
    pd.DataFrame(f_rows).to_csv("outputs/charts/flags_by_type.csv", index=False)

    # 2. source_status.csv (active + retired)
    src_chart_rows = []
    for s in source_checks:
        src_chart_rows.append({
            "id": s["id"],
            "agency": s["agency"],
            "http_status": s["http_status"],
            "verified": s["verified"],
            "is_js_only": s["is_js_only"],
            "doc_links_found": int(s["doc_links_found"]),
            "dated_docs_found": int(s["dated_docs_found"]),
            "newest_doc_date": s["newest_doc_date"],
            "status_note": s["status_note"],
        })
    for r in retired_checks:
        src_chart_rows.append({
            "id": r["id"],
            "agency": r["agency"],
            "http_status": r["http_status"],
            "verified": "no",
            "is_js_only": 0,
            "doc_links_found": 0,
            "dated_docs_found": 0,
            "newest_doc_date": "",
            "status_note": r["flag_type"],
        })
    pd.DataFrame(src_chart_rows).to_csv("outputs/charts/source_status.csv", index=False)

    # 3. crosscheck_match_rates.csv
    mc_rows = [
        {
            "crosscheck_name": "ULURP_CPC_PDFs_vs_ZAP_Projects",
            "status": "COMPLETED",
            "numerator": ulurp_sum["matched_count"],
            "denominator": ulurp_sum["unique_ulurps_extracted"],
            "match_rate_pct": ulurp_sum["match_rate_pct"],
        },
        {
            "crosscheck_name": "ZAP_BBL_vs_PLUTO_all_rows",
            "status": "COMPLETED",
            "numerator": bbl_sum["row_match_all"]["numerator"],
            "denominator": bbl_sum["row_match_all"]["denominator"],
            "match_rate_pct": bbl_sum["row_match_all"]["rate_pct"],
        },
        {
            "crosscheck_name": "ZAP_BBL_vs_PLUTO_valid_10digit",
            "status": "COMPLETED",
            "numerator": bbl_sum["row_match_valid_format"]["numerator"],
            "denominator": bbl_sum["row_match_valid_format"]["denominator"],
            "match_rate_pct": bbl_sum["row_match_valid_format"]["rate_pct"],
        },
        {
            "crosscheck_name": "ZAP_BBL_vs_PLUTO_unique_bbls",
            "status": "COMPLETED",
            "numerator": bbl_sum["unique_bbl_match"]["numerator"],
            "denominator": bbl_sum["unique_bbl_match"]["denominator"],
            "match_rate_pct": bbl_sum["unique_bbl_match"]["rate_pct"],
        },
        {
            "crosscheck_name": "ZAP_BBL_vs_PLUTO_validated_true",
            "status": "COMPLETED",
            "numerator": bbl_sum["row_match_validated_true"]["numerator"],
            "denominator": bbl_sum["row_match_validated_true"]["denominator"],
            "match_rate_pct": bbl_sum["row_match_validated_true"]["rate_pct"],
        },
        {
            "crosscheck_name": "ZAP_BBL_vs_PLUTO_validated_false_or_empty",
            "status": "COMPLETED",
            "numerator": bbl_sum["row_match_validated_false"]["numerator"],
            "denominator": bbl_sum["row_match_validated_false"]["denominator"],
            "match_rate_pct": bbl_sum["row_match_validated_false"]["rate_pct"],
        },
    ]
    pd.DataFrame(mc_rows).to_csv("outputs/charts/crosscheck_match_rates.csv", index=False)

    # 4. cityrecord_notices_by_month.csv
    hm_df = pd.read_csv("outputs/cityrecord_cpc_bsa_hearings_monthly.csv")
    piv = hm_df.pivot_table(
        index="year_month",
        columns="agency_group",
        values="public_hearing_notices",
        aggfunc="sum",
        fill_value=0,
    ).reset_index()
    piv = piv.rename(columns={
        "City Planning": "city_planning_hearings",
        "Board of Standards and Appeals": "bsa_hearings",
    })
    piv["total_hearings"] = piv["city_planning_hearings"] + piv["bsa_hearings"]
    piv.sort_values("year_month").to_csv("outputs/charts/cityrecord_notices_by_month.csv", index=False)

    # 5. null_rates_top10.csv across all 4 datasets
    all_cols = []
    for prof in [prof_cr, prof_zp, prof_zap, prof_pluto]:
        ds = prof["dataset"]
        for c in prof["columns"]:
            all_cols.append({
                "dataset": ds,
                "column": c["column"],
                "null_or_empty_count": c["null_or_empty_count"],
                "null_or_empty_pct": c["null_or_empty_pct"],
            })
    top10 = sorted(all_cols, key=lambda x: (-x["null_or_empty_pct"], x["dataset"], x["column"]))[:10]
    pd.DataFrame(top10).to_csv("outputs/charts/null_rates_top10.csv", index=False)
    print("Regenerated core chart CSVs in outputs/charts/ (including zap_projects in null_rates_top10.csv).")


if __name__ == "__main__":
    main()
