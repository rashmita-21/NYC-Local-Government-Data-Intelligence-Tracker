"""Profile local NYC datasets using chunked pandas reads (never loading large CSVs fully into RAM)."""

import hashlib
import json
import os
import re
import time
from collections import Counter
import pandas as pd

CHUNK_SIZE = 50000

DATASETS = [
    {
        "name": "city_record",
        "path": "City_Record_Online.csv",
        "key_cols": ["RequestID"],
        "date_cols": ["StartDate", "EndDate", "DueDate", "EventDate"],
        "cat_cols": ["SectionName", "AgencyName", "TypeOfNoticeDescription", "CategoryDescription"],
    },
    {
        "name": "zap_bbl",
        "path": "zapprojectbbls_20261109csv/zap_projectbbls.csv",
        "key_cols": ["project_id", "bbl"],
        "date_cols": ["validated_date"],
        "cat_cols": ["validated_borough", "validated", "unverified_borough"],
    },
    {
        "name": "zap_projects",
        "path": "zap_projects.csv",
        "key_cols": ["project_id"],
        "date_cols": ["app_filed_date", "noticed_date", "certified_referred", "approval_date", "completed_date", "current_milestone_date"],
        "cat_cols": ["project_status", "public_status", "ulurp_non", "borough", "applicant_type", "current_milestone"],
    },
    {
        "name": "pluto",
        "path": "nyc_pluto_26v3_csv/pluto_26v3.csv",
        "key_cols": ["bbl"],
        "date_cols": ["appdate"],
        "cat_cols": ["borough", "borocode", "landuse", "bldgclass", "version", "ownertype"],
    },
]

INT_RE = re.compile(r"^-?\d+$")
FLOAT_RE = re.compile(r"^-?\d+\.\d+$")
BOOL_RE = re.compile(r"^(true|false)$", re.IGNORECASE)


def classify_value(v: str) -> str:
    if v is None or v == "":
        return "empty"
    if BOOL_RE.match(v):
        return "bool"
    if INT_RE.match(v):
        return "int"
    if FLOAT_RE.match(v):
        return "float"
    return "str"


def profile_csv(cfg: dict) -> dict:
    t0 = time.time()
    name = cfg["name"]
    path = cfg["path"]
    if not os.path.exists(path):
        return {"dataset": name, "path": path, "exists": False}

    file_size = os.path.getsize(path)
    total_rows = 0
    columns = None
    null_counts = Counter()
    pattern_counts = {}
    cat_counters = {c: Counter() for c in cfg["cat_cols"]}
    date_stats = {
        c: {"min": None, "max": None, "valid_count": 0, "invalid_count": 0}
        for c in cfg["date_cols"]
    }
    row_hashes = set()
    exact_duplicate_rows = 0
    key_seen = set()
    key_duplicates = 0
    sample_written = False

    reader = pd.read_csv(
        path,
        dtype=str,
        keep_default_na=False,
        chunksize=CHUNK_SIZE,
        low_memory=False,
    )

    for chunk_idx, chunk in enumerate(reader):
        if columns is None:
            columns = list(chunk.columns)
            for c in columns:
                pattern_counts[c] = Counter()

        if not sample_written:
            sample_path = f"outputs/sample_{name}.csv"
            chunk.head(20).to_csv(sample_path, index=False)
            sample_written = True

        n_chunk = len(chunk)
        total_rows += n_chunk

        # Nulls & type patterns
        for c in columns:
            s = chunk[c].astype(str).str.strip()
            empty_mask = s == ""
            n_empty = int(empty_mask.sum())
            null_counts[c] += n_empty
            non_empty = s[~empty_mask]
            if len(non_empty) > 0:
                # Sample up to 2000 per chunk per column for fast pattern classification
                sub = non_empty.iloc[:2000] if len(non_empty) > 2000 else non_empty
                for val in sub:
                    pattern_counts[c][classify_value(val)] += 1

        # Categorical value counts
        for c in cfg["cat_cols"]:
            if c in chunk.columns:
                vals = chunk[c].astype(str).str.strip().replace("", "<EMPTY>")
                cat_counters[c].update(vals.value_counts().to_dict())

        # Date ranges
        for c in cfg["date_cols"]:
            if c in chunk.columns:
                raw = chunk[c].astype(str).str.strip()
                non_empty = raw[raw != ""]
                if len(non_empty) > 0:
                    parsed = pd.to_datetime(non_empty, errors="coerce", format="mixed")
                    valid = parsed.dropna()
                    invalid_n = int(parsed.isna().sum())
                    date_stats[c]["valid_count"] += int(len(valid))
                    date_stats[c]["invalid_count"] += invalid_n
                    if len(valid) > 0:
                        cmin = valid.min().isoformat()
                        cmax = valid.max().isoformat()
                        if date_stats[c]["min"] is None or cmin < date_stats[c]["min"]:
                            date_stats[c]["min"] = cmin
                        if date_stats[c]["max"] is None or cmax > date_stats[c]["max"]:
                            date_stats[c]["max"] = cmax

        # Exact row duplicates via digest
        for row_tuple in chunk.itertuples(index=False, name=None):
            h = hashlib.blake2b("\x1f".join(row_tuple).encode("utf-8", errors="replace"), digest_size=12).digest()
            if h in row_hashes:
                exact_duplicate_rows += 1
            else:
                row_hashes.add(h)

        # Key duplicates
        kcols = [c for c in cfg["key_cols"] if c in chunk.columns]
        if kcols:
            for ktuple in chunk[kcols].itertuples(index=False, name=None):
                if any(x.strip() == "" for x in ktuple):
                    continue
                if ktuple in key_seen:
                    key_duplicates += 1
                else:
                    key_seen.add(ktuple)

    col_profiles = []
    for c in columns or []:
        nc = null_counts[c]
        pct = round((nc / total_rows) * 100, 4) if total_rows else 0.0
        pcounts = dict(pattern_counts[c])
        inferred = "empty"
        if pcounts:
            inferred = max(pcounts.items(), key=lambda x: x[1])[0]
            if len(pcounts) > 1 and "str" in pcounts:
                inferred = "mixed/str"
        col_profiles.append({
            "column": c,
            "pandas_read_dtype": "str (object)",
            "inferred_value_type": inferred,
            "sample_type_counts": pcounts,
            "null_or_empty_count": nc,
            "null_or_empty_pct": pct,
        })

    cat_summary = {}
    for c, cnt in cat_counters.items():
        cat_summary[c] = {
            "unique_count": len(cnt),
            "top_20": [{"value": k, "count": v} for k, v in cnt.most_common(20)],
        }

    elapsed = round(time.time() - t0, 2)
    profile = {
        "dataset": name,
        "path": path,
        "exists": True,
        "file_size_bytes": file_size,
        "row_count": total_rows,
        "column_count": len(columns or []),
        "columns": col_profiles,
        "exact_duplicate_rows": exact_duplicate_rows,
        "key_columns": cfg["key_cols"],
        "key_duplicate_rows_non_empty": key_duplicates,
        "unique_non_empty_keys": len(key_seen),
        "date_ranges": date_stats,
        "categorical_value_counts": cat_summary,
        "sample_file": f"outputs/sample_{name}.csv",
        "elapsed_seconds": elapsed,
    }

    with open(f"outputs/profile_{name}.json", "w", encoding="utf-8") as f:
        json.dump(profile, f, indent=2)

    return profile


def main():
    summary = {}
    for cfg in DATASETS:
        print(f"Profiling {cfg['name']} ({cfg['path']})...")
        res = profile_csv(cfg)
        summary[cfg["name"]] = {
            "exists": res.get("exists"),
            "row_count": res.get("row_count"),
            "column_count": res.get("column_count"),
            "exact_duplicate_rows": res.get("exact_duplicate_rows"),
            "key_duplicate_rows_non_empty": res.get("key_duplicate_rows_non_empty"),
            "elapsed_seconds": res.get("elapsed_seconds"),
        }
        print(f"  Done: rows={res.get('row_count')} cols={res.get('column_count')} exact_dups={res.get('exact_duplicate_rows')} time={res.get('elapsed_seconds')}s")

    # Check if ZAP project data CSV exists anywhere
    zap_proj_candidates = [
        f for f in os.listdir(".")
        if f.lower().endswith(".csv") and "zap" in f.lower() and "bbl" not in f.lower()
    ]
    print("ZAP Project Data CSV candidates:", zap_proj_candidates)
    summary["zap_project_data_present"] = len(zap_proj_candidates) > 0

    with open("outputs/profile_overview.json", "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2)


if __name__ == "__main__":
    import sys
    only = sys.argv[1] if len(sys.argv) > 1 else None
    if only:
        for cfg in DATASETS:
            if cfg["name"] == only:
                res = profile_csv(cfg)
                print(f"Profiled {only}: rows={res.get('row_count')} cols={res.get('column_count')} exact_dups={res.get('exact_duplicate_rows')} time={res.get('elapsed_seconds')}s")
    else:
        main()
