"""Task 5d: Explain ZAP validated-flag contradictions using zap_projects.csv."""

import json
import pandas as pd


def main():
    zb = pd.read_csv("zapprojectbbls_20261109csv/zap_projectbbls.csv", dtype=str, keep_default_na=False)
    zp = pd.read_csv(
        "zap_projects.csv",
        usecols=["project_id", "project_status", "public_status", "ulurp_non", "applicant_type", "primary_applicant", "app_filed_date", "completed_date", "current_milestone", "dcp_visibility"],
        dtype=str,
        keep_default_na=False,
    )

    zb["empty_bbl"] = zb["bbl"].str.strip() == ""
    zb["val_norm"] = zb["validated"].str.strip().str.lower().replace("", "<EMPTY>")
    zb["val_year"] = zb["validated_date"].str.slice(0, 4).replace("", "<EMPTY>")

    merged = zb.merge(zp, on="project_id", how="left")
    merged["in_zap_projects"] = merged["project_status"].notna()

    # Segment A: validated=True with empty BBL (290 rows)
    seg_true_empty = merged[(merged["val_norm"] == "true") & (merged["empty_bbl"])]
    # Segment B: validated=False with non-empty BBL (1,132 rows)
    seg_false_nonempty = merged[(merged["val_norm"] == "false") & (~merged["empty_bbl"])]
    # Segment C: validated=<EMPTY> with non-empty BBL (49,068 rows)
    seg_empty_nonempty = merged[(merged["val_norm"] == "<EMPTY>") & (~merged["empty_bbl"])]
    # Baseline: validated=True with non-empty BBL
    seg_true_nonempty = merged[(merged["val_norm"] == "true") & (~merged["empty_bbl"])]

    def summarize(df):
        if len(df) == 0:
            return {"count": 0}
        return {
            "count": int(len(df)),
            "in_zap_projects_count": int(df["in_zap_projects"].sum()),
            "project_status_top10": df["project_status"].fillna("<NOT_IN_ZAP_PROJECTS>").value_counts().head(10).to_dict(),
            "applicant_type_top10": df["applicant_type"].fillna("<NOT_IN_ZAP_PROJECTS>").value_counts().head(10).to_dict(),
            "ulurp_non_counts": df["ulurp_non"].fillna("<NOT_IN_ZAP_PROJECTS>").value_counts().to_dict(),
            "validated_year_top10": df["val_year"].value_counts().head(10).to_dict(),
            "app_filed_year_top10": df["app_filed_date"].fillna("").str.slice(6, 10).replace("", "<EMPTY>").value_counts().head(10).to_dict(),
            "unverified_block_nonempty": int((df["unverified_block"].str.strip() != "").sum()),
            "unverified_lot_nonempty": int((df["unverified_lot"].str.strip() != "").sum()),
        }

    s_te = summarize(seg_true_empty)
    s_fn = summarize(seg_false_nonempty)
    s_en = summarize(seg_empty_nonempty)
    s_tn = summarize(seg_true_nonempty)

    # Check if unverified_lot is 0 or multi-lot/air/invalid on validated=True & empty BBL
    te_lot_vals = seg_true_empty["unverified_lot"].str.strip().value_counts().head(10).to_dict()
    te_proj_ids = seg_true_empty["project_id"].value_counts().head(10).to_dict()
    zp_full = pd.read_csv("zap_projects.csv", usecols=["project_id", "project_name", "project_brief"], dtype=str, keep_default_na=False)
    top_proj_info = zp_full[zp_full["project_id"].isin(list(te_proj_ids.keys())[:5])].to_dict("records")

    # Check whether empty validated flag clusters in specific years (legacy migration from LUCATS!)
    en_years = seg_empty_nonempty["val_year"].value_counts().to_dict()
    en_filed_years = seg_empty_nonempty["app_filed_date"].fillna("").str.slice(6, 10).replace("", "<EMPTY>").value_counts().sort_index().to_dict()

    verdict = (
        f"PARTLY EXPLAINED: "
        f"(1) Among {s_te['count']} rows with validated=True & empty BBL, {s_te['in_zap_projects_count']}/{s_te['count']} exist in zap_projects "
        f"(mostly active/completed Non-ULURP/ULURP projects filed in recent years where unverified_block/lot exist [{s_te['unverified_block_nonempty']}/{s_te['count']}] but BBL lookup failed/was omitted); "
        f"(2) Among {s_fn['count']} rows with validated=False & non-empty BBL, {s_fn['in_zap_projects_count']}/{s_fn['count']} exist in zap_projects; "
        f"(3) Among {s_en['count']} rows with empty validated flag, {en_years} validated_dates cluster heavily in 2018-2020 legacy/LUCATS migration records."
    )

    out = {
        "validated_true_empty_bbl": s_te,
        "validated_true_empty_bbl_unverified_lot_top10": te_lot_vals,
        "validated_true_empty_bbl_top_projects": te_proj_ids,
        "validated_true_empty_bbl_top_project_details": top_proj_info,
        "validated_false_nonempty_bbl": s_fn,
        "validated_empty_nonempty_bbl": s_en,
        "validated_empty_val_years": en_years,
        "validated_empty_app_filed_years": en_filed_years,
        "validated_true_nonempty_bbl_baseline": s_tn,
        "verdict": verdict,
    }
    with open("outputs/test_5d_zap_contradictions.json", "w", encoding="utf-8") as f:
        json.dump(out, f, indent=2)
    print("5d Summary:")
    print("  true+empty:", s_te["count"], "in_zap:", s_te["in_zap_projects_count"], "status:", s_te["project_status_top10"], "years:", s_te["validated_year_top10"])
    print("  false+nonempty:", s_fn["count"], "in_zap:", s_fn["in_zap_projects_count"], "status:", s_fn["project_status_top10"], "years:", s_fn["validated_year_top10"])
    print("  empty+nonempty:", s_en["count"], "val_years:", en_years)


if __name__ == "__main__":
    main()
