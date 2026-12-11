"""Task 5b: Test hypotheses for unmatched ZAP BBLs using PLUTOChangeFile26v3, Socrata DTM tables, and zap_projects.csv."""

import json
import os
import re
import time
from collections import Counter
import pandas as pd
import requests

USER_AGENT = "NYC-Gov-Data-Intelligence-Tracker/1.1 (+public-interest-research; polite-2.5s-delay)"
FLOAT_ZERO_RE = re.compile(r"^(\d+)\.0+$")


def norm_bbl(val: str) -> str:
    s = (val or "").strip()
    m = FLOAT_ZERO_RE.match(s)
    if m:
        s = m.group(1)
    if s.isdigit() and len(s) == 10:
        return s
    return ""


def fetch_socrata_bbls(session: requests.Session, view_id: str, cols: list[str], label: str) -> set[str]:
    os.makedirs("cache", exist_ok=True)
    cache_path = f"cache/socrata_dtm_{view_id}.csv"
    if not os.path.exists(cache_path):
        select_str = ",".join(cols)
        all_chunks = []
        offset = 0
        limit = 50000
        while True:
            url = f"https://data.cityofnewyork.us/resource/{view_id}.csv?$select={select_str}&$limit={limit}&$offset={offset}"
            r = session.get(url, timeout=60)
            if r.status_code != 200:
                print(f"  Socrata {label} ({view_id}) HTTP {r.status_code}")
                break
            lines = r.text.strip().splitlines()
            if len(lines) <= 1:
                break
            all_chunks.append(r.text if offset == 0 else "\n".join(lines[1:]))
            print(f"  Fetched {label} ({view_id}) offset={offset} rows={len(lines)-1}")
            if len(lines) - 1 < limit:
                break
            offset += limit
            time.sleep(2.5)
        if all_chunks:
            with open(cache_path, "w", encoding="utf-8") as f:
                f.write("\n".join(all_chunks))
        time.sleep(2.5)

    bbl_set = set()
    if os.path.exists(cache_path):
        df = pd.read_csv(cache_path, dtype=str, keep_default_na=False)
        for c in cols:
            if c in df.columns:
                for val in df[c]:
                    nb = norm_bbl(val)
                    if nb:
                        bbl_set.add(nb)
    return bbl_set


def main():
    os.makedirs("outputs", exist_ok=True)
    session = requests.Session()
    session.headers.update({"User-Agent": USER_AGENT})

    # 1. Build PLUTO 26v3 BBL set & Block set (boro + block)
    print("Loading PLUTO 26v3 BBLs and blocks...")
    pluto_bbls = set()
    pluto_blocks = set()
    for chunk in pd.read_csv(
        "nyc_pluto_26v3_csv/pluto_26v3.csv",
        usecols=["bbl"],
        dtype=str,
        keep_default_na=False,
        chunksize=50000,
    ):
        for raw in chunk["bbl"]:
            nb = norm_bbl(raw)
            if nb:
                pluto_bbls.add(nb)
                pluto_blocks.add(nb[:6])  # boro(1) + block(5)

    # 2. Load PLUTOChangeFile26v3 BBLs
    removed_df = pd.read_csv("PLUTOChangeFile26v3/pluto_removed_records.csv", dtype=str, keep_default_na=False)
    removed_bbls = {norm_bbl(x) for x in removed_df["bbl"] if norm_bbl(x)}
    removed_appbbls = {norm_bbl(x) for x in removed_df["appbbl"] if norm_bbl(x)}

    applied_df = pd.read_csv("PLUTOChangeFile26v3/pluto_changes_applied.csv", dtype=str, keep_default_na=False)
    applied_bbls = {norm_bbl(x) for x in applied_df["bbl"] if norm_bbl(x)}

    not_applied_df = pd.read_csv("PLUTOChangeFile26v3/pluto_changes_not_applied.csv", dtype=str, keep_default_na=False)
    not_applied_bbls = {norm_bbl(x) for x in not_applied_df["bbl"] if norm_bbl(x)}

    print(f"PLUTOChangeFile: removed={len(removed_bbls)}, removed_appbbl={len(removed_appbbls)}, applied={len(applied_bbls)}, not_applied={len(not_applied_bbls)}")

    # 3. Fetch Socrata Digital Tax Map condo/sub/air BBL tables
    condo_bbls = fetch_socrata_bbls(session, "p8u6-a6it", ["condo_base_bbl", "condo_billing_bbl"], "DTM Condominiums")
    condo_unit_bbls = fetch_socrata_bbls(session, "eguu-7ie3", ["condo_base_bbl", "unit_bbl"], "DTM Condo Units")
    sub_bbls = fetch_socrata_bbls(session, "ag5u-vnw2", ["parent_bbl", "sub_lot_bbl"], "DTM Subterranean")
    air_bbls = fetch_socrata_bbls(session, "mdja-si6a", ["parent_bbl", "air_lot_bbl"], "DTM Air Lots")
    print(f"DTM sets: condo={len(condo_bbls)}, condo_units={len(condo_unit_bbls)}, sub={len(sub_bbls)}, air={len(air_bbls)}")

    # 4. Load ZAP BBLs & ZAP Projects
    zb = pd.read_csv("zapprojectbbls_20261109csv/zap_projectbbls.csv", dtype=str, keep_default_na=False)
    zp = pd.read_csv(
        "zap_projects.csv",
        usecols=["project_id", "project_status", "ulurp_non", "applicant_type", "app_filed_date", "completed_date"],
        dtype=str,
        keep_default_na=False,
    )
    merged = zb.merge(zp, on="project_id", how="left")

    # Classify every unmatched row in ZAP BBL
    unmatched_rows = []
    cause_counts = Counter()
    by_boro = Counter()
    by_val_year = Counter()
    by_proj_status = Counter()
    by_ulurp_non = Counter()
    remainder_block_exists_in_pluto = 0
    remainder_block_missing_in_pluto = 0
    remainder_old_project_pre2015 = 0
    remainder_non_complete_or_withdrawn = 0
    remainder_samples = []

    for row in merged.itertuples(index=False):
        raw_bbl = (row.bbl or "").strip()
        nb = norm_bbl(raw_bbl)
        if nb and nb in pluto_bbls:
            continue  # Matched

        # Unmatched row
        boro_label = (row.validated_borough or row.unverified_borough or "<EMPTY>").strip() or "<EMPTY>"
        val_yr = (row.validated_date or "")[:4] or "<EMPTY>"
        p_status = row.project_status if pd.notna(row.project_status) and row.project_status != "" else "<NOT_IN_ZAP_PROJECTS>"
        u_non = row.ulurp_non if pd.notna(row.ulurp_non) and row.ulurp_non != "" else "<EMPTY_OR_MISSING>"
        by_boro[boro_label] += 1
        by_val_year[val_yr] += 1
        by_proj_status[p_status] += 1
        by_ulurp_non[u_non] += 1

        lot_num = int(nb[6:]) if nb else -1

        # Hierarchical root-cause attribution (mutually exclusive)
        if not nb:
            cause = "empty_or_invalid_bbl_in_zap"
        elif nb in removed_bbls or nb in removed_appbbls:
            cause = "pluto_removed_or_merged_lot"
        elif nb in condo_bbls or nb in condo_unit_bbls or (7500 <= lot_num <= 7599) or (1000 <= lot_num <= 6999):
            # Condo unit lots (1001-6999) or condo billing lots (7501-7599) or verified in DTM Condo tables
            cause = "condo_unit_or_billing_lot"
        elif nb in sub_bbls or nb in air_bbls:
            cause = "subterranean_or_air_lot"
        else:
            # Check remainder against PLUTO block & project status/age
            blk_exists = nb[:6] in pluto_blocks
            if blk_exists:
                remainder_block_exists_in_pluto += 1
            else:
                remainder_block_missing_in_pluto += 1

            filed_yr_str = (row.app_filed_date or "")[6:10] if pd.notna(row.app_filed_date) else ""
            proj_yr_prefix = row.project_id[1:5] if row.project_id.startswith("P") and row.project_id[1:5].isdigit() else (row.project_id[:4] if row.project_id[:4].isdigit() else "")
            if (filed_yr_str.isdigit() and int(filed_yr_str) < 2018) or (proj_yr_prefix.isdigit() and int(proj_yr_prefix) < 2018):
                remainder_old_project_pre2015 += 1
            if p_status in ("Withdrawn-Other", "Terminated", "Terminated-Applicant Unresponsive"):
                remainder_non_complete_or_withdrawn += 1

            cause = "unexplained_remainder_block_in_pluto" if blk_exists else "unexplained_remainder_block_missing"
            if len(remainder_samples) < 25:
                remainder_samples.append({
                    "project_id": row.project_id,
                    "bbl": nb,
                    "borough": boro_label,
                    "validated": row.validated,
                    "validated_date": row.validated_date,
                    "project_status": p_status,
                    "block_in_pluto": blk_exists,
                })

        cause_counts[cause] += 1
        unmatched_rows.append((nb, cause))

    total_unmatched = len(unmatched_rows)
    non_empty_unmatched = total_unmatched - cause_counts["empty_or_invalid_bbl_in_zap"]
    explained_causes = (
        cause_counts["empty_or_invalid_bbl_in_zap"]
        + cause_counts["pluto_removed_or_merged_lot"]
        + cause_counts["condo_unit_or_billing_lot"]
        + cause_counts["subterranean_or_air_lot"]
    )
    unexplained_total = (
        cause_counts["unexplained_remainder_block_in_pluto"]
        + cause_counts["unexplained_remainder_block_missing"]
    )

    # Also test unique unmatched BBLs breakdown
    unique_cause_map = {}
    for nb, c in unmatched_rows:
        if nb and nb not in unique_cause_map:
            unique_cause_map[nb] = c
    unique_cause_counts = Counter(unique_cause_map.values())

    # Chart CSV: outputs/charts/unmatched_bbl_causes.csv
    chart_rows = [
        {
            "cause": k,
            "row_count": v,
            "pct_of_unmatched_rows": round(v / total_unmatched * 100, 4) if total_unmatched else 0.0,
        }
        for k, v in cause_counts.most_common()
    ]
    pd.DataFrame(chart_rows).to_csv("outputs/charts/unmatched_bbl_causes.csv", index=False)

    verdict = (
        f"PARTLY EXPLAINED: {explained_causes}/{total_unmatched} ({round(explained_causes/total_unmatched*100, 2)}%) "
        f"unmatched rows are explained by empty BBLs ({cause_counts['empty_or_invalid_bbl_in_zap']}), "
        f"PLUTO 26v3 removed/merged records ({cause_counts['pluto_removed_or_merged_lot']}), "
        f"condo unit/billing lots ({cause_counts['condo_unit_or_billing_lot']}), and subterranean/air lots ({cause_counts['subterranean_or_air_lot']}); "
        f"{unexplained_total}/{total_unmatched} ({round(unexplained_total/total_unmatched*100, 2)}%) remain unexplained by those tables, "
        f"of which {remainder_block_exists_in_pluto}/{unexplained_total} ({round(remainder_block_exists_in_pluto/unexplained_total*100, 2)}%) "
        f"share an active tax block in PLUTO 26v3 (indicating lot-level renumbering/merger prior to 26v3) and "
        f"{remainder_old_project_pre2015}/{unexplained_total} ({round(remainder_old_project_pre2015/unexplained_total*100, 2)}%) belong to pre-2018 projects."
    )

    out = {
        "total_zap_rows": len(merged),
        "total_unmatched_rows": total_unmatched,
        "non_empty_unmatched_rows": non_empty_unmatched,
        "unique_valid_unmatched_bbls": len(unique_cause_map),
        "cause_counts_rows": dict(cause_counts),
        "cause_pcts_rows": {k: round(v / total_unmatched * 100, 4) for k, v in cause_counts.items()},
        "cause_counts_unique_bbls": dict(unique_cause_counts),
        "explained_rows": explained_causes,
        "explained_pct": round(explained_causes / total_unmatched * 100, 4),
        "unexplained_rows": unexplained_total,
        "unexplained_pct": round(unexplained_total / total_unmatched * 100, 4),
        "extra_test_on_remainder": {
            "remainder_total": unexplained_total,
            "block_exists_in_pluto_26v3": remainder_block_exists_in_pluto,
            "block_missing_in_pluto_26v3": remainder_block_missing_in_pluto,
            "pre_2018_projects": remainder_old_project_pre2015,
            "withdrawn_or_terminated_projects": remainder_non_complete_or_withdrawn,
            "sample_remainder": remainder_samples,
        },
        "unmatched_by_borough": dict(by_boro),
        "unmatched_by_validated_year": dict(by_val_year),
        "unmatched_by_project_status": dict(by_proj_status),
        "unmatched_by_ulurp_non": dict(by_ulurp_non),
        "verdict": verdict,
    }
    with open("outputs/test_5b_unmatched_bbls.json", "w", encoding="utf-8") as f:
        json.dump(out, f, indent=2)
    print(verdict)


if __name__ == "__main__":
    main()
