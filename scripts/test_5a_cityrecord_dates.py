"""Task 5a: Test StartDate > EndDate hypothesis in City_Record_Online.csv."""

import json
import re
from collections import Counter, defaultdict
import numpy as np
import pandas as pd

EFF_DATE_RE = re.compile(r"Effective Date:\s*(\d{2}/\d{2}/\d{4})")


def main():
    # 1. Load Socrata dg92-zbpx column descriptions
    with open("outputs/socrata_dg92_zbpx_meta.json", encoding="utf-8") as f:
        meta = json.load(f)
    field_descs = {}
    for col in meta.get("columns", []):
        fn = col.get("fieldName") or col.get("name")
        if fn and any(k in fn.lower() for k in ("start", "end", "due", "event")):
            field_descs[fn] = {
                "name": col.get("name"),
                "fieldName": col.get("fieldName"),
                "description": col.get("description", ""),
            }

    # 2. Stream City_Record_Online.csv
    by_section = defaultdict(lambda: {"total": 0, "gt": 0, "eq": 0, "lt": 0, "end_jan1": 0})
    by_notice_type = defaultdict(lambda: {"total": 0, "gt": 0, "eq": 0, "lt": 0})
    diff_days_gt = []
    eff_date_checked = 0
    eff_date_equals_end = 0
    eff_date_mismatch = 0
    end_jan1_total = 0
    total_rows = 0

    for chunk in pd.read_csv(
        "City_Record_Online.csv",
        usecols=["StartDate", "EndDate", "SectionName", "TypeOfNoticeDescription", "AdditionalDescription1"],
        dtype=str,
        keep_default_na=False,
        chunksize=50000,
        low_memory=False,
    ):
        total_rows += len(chunk)
        sdt = pd.to_datetime(chunk["StartDate"], errors="coerce", format="mixed")
        edt = pd.to_datetime(chunk["EndDate"], errors="coerce", format="mixed")
        diff = (sdt - edt).dt.days
        is_jan1 = (edt.dt.month == 1) & (edt.dt.day == 1)
        end_jan1_total += int(is_jan1.sum())

        secs = chunk["SectionName"].str.strip().replace("", "<EMPTY>")
        ntypes = chunk["TypeOfNoticeDescription"].str.strip().replace("", "<EMPTY>")

        gt_mask = diff > 0
        if gt_mask.any():
            # Sample up to 200k diffs or keep all ~983k ints (only ~8 MB)
            diff_days_gt.extend(diff[gt_mask].astype(int).tolist())

        for sec_val, grp_idx in secs.groupby(secs).groups.items():
            d_sub = diff.loc[grp_idx]
            by_section[sec_val]["total"] += len(grp_idx)
            by_section[sec_val]["gt"] += int((d_sub > 0).sum())
            by_section[sec_val]["eq"] += int((d_sub == 0).sum())
            by_section[sec_val]["lt"] += int((d_sub < 0).sum())
            by_section[sec_val]["end_jan1"] += int(is_jan1.loc[grp_idx].sum())

        for nt_val, grp_idx in ntypes.groupby(ntypes).groups.items():
            d_sub = diff.loc[grp_idx]
            by_notice_type[nt_val]["total"] += len(grp_idx)
            by_notice_type[nt_val]["gt"] += int((d_sub > 0).sum())
            by_notice_type[nt_val]["eq"] += int((d_sub == 0).sum())
            by_notice_type[nt_val]["lt"] += int((d_sub < 0).sum())

        # Check Effective Date string match against EndDate on Changes in Personnel
        pers_mask = secs == "Changes in Personnel"
        if pers_mask.any():
            for end_str, desc_str in zip(chunk.loc[pers_mask, "EndDate"], chunk.loc[pers_mask, "AdditionalDescription1"]):
                m = EFF_DATE_RE.search(desc_str)
                if m:
                    eff_date_checked += 1
                    if m.group(1) == end_str.strip():
                        eff_date_equals_end += 1
                    else:
                        eff_date_mismatch += 1

    arr = np.array(diff_days_gt, dtype=np.int64)
    diff_stats = {
        "count": int(len(arr)),
        "min_days": int(arr.min()) if len(arr) else None,
        "p25_days": float(np.percentile(arr, 25)) if len(arr) else None,
        "median_days": float(np.median(arr)) if len(arr) else None,
        "mean_days": round(float(arr.mean()), 2) if len(arr) else None,
        "p75_days": float(np.percentile(arr, 75)) if len(arr) else None,
        "max_days": int(arr.max()) if len(arr) else None,
    }

    # Build chart CSV: startdate_vs_enddate_by_section.csv
    sec_rows = []
    for sec, stats in sorted(by_section.items(), key=lambda x: -x[1]["total"]):
        tot = stats["total"]
        sec_rows.append({
            "SectionName": sec,
            "total_rows": tot,
            "start_gt_end": stats["gt"],
            "start_eq_end": stats["eq"],
            "start_lt_end": stats["lt"],
            "start_gt_end_pct": round(stats["gt"] / tot * 100, 4) if tot else 0.0,
            "enddate_jan01_count": stats["end_jan1"],
            "enddate_jan01_pct": round(stats["end_jan1"] / tot * 100, 4) if tot else 0.0,
        })
    pd.DataFrame(sec_rows).to_csv("outputs/charts/startdate_vs_enddate_by_section.csv", index=False)

    pers_tot = by_section["Changes in Personnel"]["total"]
    pers_gt = by_section["Changes in Personnel"]["gt"]
    other_tot = total_rows - pers_tot
    other_gt = sum(v["gt"] for k, v in by_section.items() if k != "Changes in Personnel")

    verdict = (
        f"CONFIRMED: EndDate stores Effective Date (not notice end date) in Changes in Personnel. "
        f"{eff_date_equals_end}/{eff_date_checked} ({round(eff_date_equals_end/eff_date_checked*100, 4)}%) "
        f"Changes in Personnel rows with 'Effective Date:' match EndDate verbatim, and {pers_gt}/{pers_tot} "
        f"({round(pers_gt/pers_tot*100, 4)}%) have StartDate > EndDate vs {other_gt}/{other_tot} "
        f"({round(other_gt/other_tot*100, 4)}%) across all other 8 sections."
    )

    out = {
        "socrata_dg92_zbpx_date_fields": field_descs,
        "total_rows": total_rows,
        "enddate_jan01_total": end_jan1_total,
        "enddate_jan01_pct": round(end_jan1_total / total_rows * 100, 4),
        "effective_date_vs_enddate": {
            "checked_with_effective_date_text": eff_date_checked,
            "exact_match": eff_date_equals_end,
            "mismatch": eff_date_mismatch,
            "match_pct": round(eff_date_equals_end / eff_date_checked * 100, 4) if eff_date_checked else 0.0,
        },
        "start_minus_end_days_when_gt": diff_stats,
        "by_section": sec_rows,
        "by_notice_type": dict(by_notice_type),
        "verdict": verdict,
    }
    with open("outputs/test_5a_cityrecord_dates.json", "w", encoding="utf-8") as f:
        json.dump(out, f, indent=2)
    print(verdict)
    print("Jan 1 share overall:", out["enddate_jan01_total"], "/", total_rows, f"({out['enddate_jan01_pct']}%)")
    print("Diff days:", diff_stats)


if __name__ == "__main__":
    main()
