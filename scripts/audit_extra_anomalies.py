"""Audit additional targeted data quality anomalies across ZAP BBL and PLUTO."""

import json
import re
from collections import Counter
import pandas as pd

ZAP_BBL_PATH = "zapprojectbbls_20261109csv/zap_projectbbls.csv"
PLUTO_PATH = "nyc_pluto_26v3_csv/pluto_26v3.csv"
FLOAT_ZERO_RE = re.compile(r"^(\d+)\.0+$")


def main():
    # 1. ZAP BBL deeper checks
    zap_df = pd.read_csv(ZAP_BBL_PATH, dtype=str, keep_default_na=False)
    empty_bbl = zap_df["bbl"].str.strip() == ""
    val_true = zap_df["validated"].str.strip().str.lower() == "true"
    val_false = zap_df["validated"].str.strip().str.lower() == "false"
    val_empty = zap_df["validated"].str.strip() == ""

    val_true_empty_bbl = int((val_true & empty_bbl).sum())
    val_true_empty_val_boro = int((val_true & (zap_df["validated_borough"].str.strip() == "")).sum())
    val_false_nonempty_bbl = int((val_false & (~empty_bbl)).sum())
    val_empty_nonempty_bbl = int((val_empty & (~empty_bbl)).sum())

    boro_mismatch = int((
        (zap_df["validated_borough"].str.strip() != "")
        & (zap_df["unverified_borough"].str.strip() != "")
        & (zap_df["validated_borough"].str.strip().str.lower() != zap_df["unverified_borough"].str.strip().str.lower())
    ).sum())

    # Condo billing lots (lot 7501-7599) among unmatched BBLs
    pluto_bbls = set()
    pluto_anomalies = Counter()
    pluto_yearbuilt_gt_2026 = 0
    pluto_assesstot_lt_land = 0
    pluto_zero_lotarea = 0

    for chunk in pd.read_csv(
        PLUTO_PATH,
        usecols=["bbl", "appbbl", "yearbuilt", "lotarea", "assessland", "assesstot"],
        dtype=str,
        keep_default_na=False,
        chunksize=50000,
        low_memory=False,
    ):
        for raw_bbl in chunk["bbl"]:
            m = FLOAT_ZERO_RE.match(raw_bbl.strip())
            if m:
                pluto_bbls.add(m.group(1))
            elif raw_bbl.strip().isdigit() and len(raw_bbl.strip()) == 10:
                pluto_bbls.add(raw_bbl.strip())

        app_nonempty = chunk["appbbl"].str.strip()
        app_nonempty = app_nonempty[app_nonempty != ""]
        pluto_anomalies["appbbl_float_trailing_zeros"] += int(app_nonempty.str.match(r"^\d+\.0+$").sum())

        yb = pd.to_numeric(chunk["yearbuilt"], errors="coerce")
        pluto_yearbuilt_gt_2026 += int((yb > 2026).sum())

        la = pd.to_numeric(chunk["lotarea"], errors="coerce")
        pluto_zero_lotarea += int((la == 0).sum())

        aland = pd.to_numeric(chunk["assessland"], errors="coerce")
        atot = pd.to_numeric(chunk["assesstot"], errors="coerce")
        pluto_assesstot_lt_land += int((atot < aland).sum())

    # Check unmatched ZAP BBLs breakdown
    unmatched_total = 0
    unmatched_condo_75xx = 0
    unmatched_empty_bbl = 0
    unmatched_other = 0
    for b in zap_df["bbl"]:
        bs = b.strip()
        if bs == "":
            unmatched_total += 1
            unmatched_empty_bbl += 1
        elif bs not in pluto_bbls:
            unmatched_total += 1
            if len(bs) == 10 and bs[6:8] == "75":
                unmatched_condo_75xx += 1
            else:
                unmatched_other += 1

    res = {
        "zap_bbl_anomalies": {
            "total_rows": len(zap_df),
            "empty_bbl_rows": int(empty_bbl.sum()),
            "validated_true_with_empty_bbl": val_true_empty_bbl,
            "validated_true_with_empty_validated_borough": val_true_empty_val_boro,
            "validated_false_with_nonempty_bbl": val_false_nonempty_bbl,
            "validated_empty_with_nonempty_bbl": val_empty_nonempty_bbl,
            "validated_vs_unverified_borough_mismatch": boro_mismatch,
            "unmatched_total_rows": unmatched_total,
            "unmatched_empty_bbl_rows": unmatched_empty_bbl,
            "unmatched_condo_billing_75xx_rows": unmatched_condo_75xx,
            "unmatched_other_rows": unmatched_other,
        },
        "pluto_anomalies": {
            "appbbl_float_trailing_zeros": pluto_anomalies["appbbl_float_trailing_zeros"],
            "yearbuilt_gt_2026": pluto_yearbuilt_gt_2026,
            "lotarea_eq_0": pluto_zero_lotarea,
            "assesstot_lt_assessland": pluto_assesstot_lt_land,
        },
    }
    with open("outputs/extra_anomalies.json", "w", encoding="utf-8") as f:
        json.dump(res, f, indent=2)
    print(json.dumps(res, indent=2))


if __name__ == "__main__":
    main()
