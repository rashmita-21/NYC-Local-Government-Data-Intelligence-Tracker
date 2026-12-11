"""Cross-check ZAP BBLs against PLUTO 26v3 (chunked reads, format audit, match rates)."""

import json
import re
import time
from collections import Counter
import pandas as pd

CHUNK_SIZE = 50000
ZAP_BBL_PATH = "zapprojectbbls_20261109csv/zap_projectbbls.csv"
PLUTO_PATH = "nyc_pluto_26v3_csv/pluto_26v3.csv"

BORO_NAME_TO_CODE = {
    "manhattan": "1",
    "mn": "1",
    "bronx": "2",
    "bx": "2",
    "brooklyn": "3",
    "bk": "3",
    "queens": "4",
    "qn": "4",
    "staten island": "5",
    "si": "5",
}

FLOAT_ZERO_RE = re.compile(r"^(\d+)\.0+$")


def normalize_bbl(raw: str):
    """Return (normalized_10_digit_or_None, format_issue_tag)."""
    if raw is None:
        return None, "null_or_empty"
    s = raw.strip()
    if s == "":
        return None, "null_or_empty"
    issue = "ok"
    m = FLOAT_ZERO_RE.match(s)
    if m:
        s = m.group(1)
        issue = "float_trailing_zeros"
    elif "." in s:
        return None, "non_integer_decimal"
    if not s.isdigit():
        return None, "non_digit_chars"
    if len(s) != 10:
        return None, f"wrong_length_{len(s)}"
    if s[0] not in {"1", "2", "3", "4", "5"}:
        return s, f"invalid_boro_code_{s[0]}"
    return s, issue


def main():
    t0 = time.time()
    print("Scanning PLUTO BBLs in chunks...")
    pluto_bbls = set()
    pluto_total_rows = 0
    pluto_fmt_counts = Counter()
    pluto_boro_counts = Counter()
    pluto_mismatch_constructed = 0
    pluto_sample_anomalies = []

    reader = pd.read_csv(
        PLUTO_PATH,
        usecols=["borough", "block", "lot", "borocode", "bbl"],
        dtype=str,
        keep_default_na=False,
        chunksize=CHUNK_SIZE,
        low_memory=False,
    )
    for chunk in reader:
        pluto_total_rows += len(chunk)
        for row in chunk.itertuples(index=False, name=None):
            borough, block, lot, borocode, raw_bbl = row
            norm, issue = normalize_bbl(raw_bbl)
            pluto_fmt_counts[issue] += 1
            if norm:
                pluto_bbls.add(norm)
                pluto_boro_counts[norm[0]] += 1
                bc = borocode.strip()
                blk = block.strip()
                lt = lot.strip()
                if bc.isdigit() and blk.isdigit() and lt.isdigit():
                    constructed = f"{bc}{blk.zfill(5)}{lt.zfill(4)}"
                    if constructed != norm:
                        pluto_mismatch_constructed += 1
                        if len(pluto_sample_anomalies) < 10:
                            pluto_sample_anomalies.append({
                                "source": "pluto",
                                "raw_bbl": raw_bbl,
                                "normalized_bbl": norm,
                                "constructed_bbl": constructed,
                                "issue": "bbl_vs_borocode_block_lot_mismatch",
                            })
            else:
                if len(pluto_sample_anomalies) < 20:
                    pluto_sample_anomalies.append({
                        "source": "pluto",
                        "raw_bbl": raw_bbl,
                        "normalized_bbl": "",
                        "constructed_bbl": "",
                        "issue": issue,
                    })

    print(f"PLUTO scanned: {pluto_total_rows} rows, {len(pluto_bbls)} unique normalized BBLs")
    print("PLUTO format issues:", dict(pluto_fmt_counts))

    print("Scanning ZAP BBLs in chunks...")
    zap_total_rows = 0
    zap_fmt_counts = Counter()
    zap_validated_counts = Counter()
    zap_unverified_padding_issues = Counter()
    zap_row_matched = 0
    zap_row_valid_format = 0
    zap_row_matched_validated_true = 0
    zap_row_total_validated_true = 0
    zap_row_matched_validated_false = 0
    zap_row_total_validated_false = 0
    zap_unique_valid_bbls = set()
    zap_unique_matched_bbls = set()
    unmatched_samples = []
    unmatched_by_boro = Counter()
    matched_by_boro = Counter()

    zap_reader = pd.read_csv(
        ZAP_BBL_PATH,
        dtype=str,
        keep_default_na=False,
        chunksize=CHUNK_SIZE,
        low_memory=False,
    )
    for chunk in zap_reader:
        zap_total_rows += len(chunk)
        for row in chunk.itertuples(index=False, name=None):
            # project_id,bbl,validated_borough,validated_block,validated_lot,validated,validated_date,unverified_borough,unverified_block,unverified_lot
            proj_id, raw_bbl, val_boro, val_blk, val_lot, val_flag, val_date, unv_boro, unv_blk, unv_lot = row
            zap_validated_counts[val_flag.strip() or "<EMPTY>"] += 1

            # Check padding / formatting on validated & unverified block/lot
            if val_blk.strip() and len(val_blk.strip()) != 5:
                zap_unverified_padding_issues["validated_block_len_ne_5"] += 1
            if val_lot.strip() and len(val_lot.strip()) != 4:
                zap_unverified_padding_issues["validated_lot_len_ne_4"] += 1
            if unv_blk.strip() and len(unv_blk.strip()) != 5:
                zap_unverified_padding_issues["unverified_block_unpadded"] += 1
            if unv_lot.strip() and len(unv_lot.strip()) != 4:
                zap_unverified_padding_issues["unverified_lot_unpadded"] += 1

            norm, issue = normalize_bbl(raw_bbl)
            zap_fmt_counts[issue] += 1

            is_val_true = val_flag.strip().lower() == "true"
            if is_val_true:
                zap_row_total_validated_true += 1
            else:
                zap_row_total_validated_false += 1

            in_pluto = False
            if norm is not None and not issue.startswith("invalid_boro_code"):
                zap_row_valid_format += 1
                zap_unique_valid_bbls.add(norm)
                in_pluto = norm in pluto_bbls
                if in_pluto:
                    zap_row_matched += 1
                    zap_unique_matched_bbls.add(norm)
                    matched_by_boro[norm[0]] += 1
                    if is_val_true:
                        zap_row_matched_validated_true += 1
                    else:
                        zap_row_matched_validated_false += 1
                else:
                    unmatched_by_boro[norm[0]] += 1

            if not in_pluto and len(unmatched_samples) < 500:
                lot_part = norm[6:] if norm and len(norm) == 10 else ""
                reason = "unmatched_in_pluto_26v3"
                if norm is None:
                    reason = f"invalid_bbl_format:{issue}"
                elif issue.startswith("invalid_boro_code"):
                    reason = issue
                elif lot_part.startswith("75"):
                    reason = "likely_condo_billing_lot_75xx"
                unmatched_samples.append({
                    "project_id": proj_id,
                    "raw_bbl": raw_bbl,
                    "normalized_bbl": norm or "",
                    "validated": val_flag,
                    "validated_borough": val_boro,
                    "validated_block": val_blk,
                    "validated_lot": val_lot,
                    "unverified_borough": unv_boro,
                    "unverified_block": unv_blk,
                    "unverified_lot": unv_lot,
                    "status": "UNMATCHED",
                    "reason": reason,
                })

    pd.DataFrame(unmatched_samples).to_csv("outputs/crosscheck_bbl_pluto.csv", index=False)

    summary = {
        "pluto_total_rows": pluto_total_rows,
        "pluto_unique_normalized_bbls": len(pluto_bbls),
        "pluto_bbl_format_counts": dict(pluto_fmt_counts),
        "pluto_boro_counts": dict(pluto_boro_counts),
        "pluto_bbl_vs_constructed_mismatches": pluto_mismatch_constructed,
        "zap_bbl_total_rows": zap_total_rows,
        "zap_bbl_valid_10digit_rows": zap_row_valid_format,
        "zap_bbl_format_counts": dict(zap_fmt_counts),
        "zap_validated_flag_counts": dict(zap_validated_counts),
        "zap_block_lot_padding_counts": dict(zap_unverified_padding_issues),
        "row_match_all": {
            "numerator": zap_row_matched,
            "denominator": zap_total_rows,
            "rate_pct": round((zap_row_matched / zap_total_rows) * 100, 4) if zap_total_rows else 0.0,
        },
        "row_match_valid_format": {
            "numerator": zap_row_matched,
            "denominator": zap_row_valid_format,
            "rate_pct": round((zap_row_matched / zap_row_valid_format) * 100, 4) if zap_row_valid_format else 0.0,
        },
        "row_match_validated_true": {
            "numerator": zap_row_matched_validated_true,
            "denominator": zap_row_total_validated_true,
            "rate_pct": round((zap_row_matched_validated_true / zap_row_total_validated_true) * 100, 4) if zap_row_total_validated_true else 0.0,
        },
        "row_match_validated_false": {
            "numerator": zap_row_matched_validated_false,
            "denominator": zap_row_total_validated_false,
            "rate_pct": round((zap_row_matched_validated_false / zap_row_total_validated_false) * 100, 4) if zap_row_total_validated_false else 0.0,
        },
        "unique_bbl_match": {
            "numerator": len(zap_unique_matched_bbls),
            "denominator": len(zap_unique_valid_bbls),
            "rate_pct": round((len(zap_unique_matched_bbls) / len(zap_unique_valid_bbls)) * 100, 4) if zap_unique_valid_bbls else 0.0,
        },
        "matched_by_boro": dict(matched_by_boro),
        "unmatched_by_boro": dict(unmatched_by_boro),
        "elapsed_seconds": round(time.time() - t0, 2),
    }
    with open("outputs/crosscheck_bbl_pluto_summary.json", "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2)
    print("BBL cross-check complete:", json.dumps({
        "row_match_all": summary["row_match_all"],
        "unique_bbl_match": summary["unique_bbl_match"],
    }))


if __name__ == "__main__":
    main()
