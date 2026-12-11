"""Task 5f: Normalize City Record's 313 AgencyName strings and measure collapse ratio."""

import json
import re
from collections import Counter, defaultdict
import pandas as pd

ABBREV_REPLACEMENTS = [
    (r"^dept\.?\s+of\s+", "department of "),
    (r"^department\s+of\s+", "department of "),
    (r"^admin\.?\s+for\s+", "administration for "),
    (r"\bsvcs\b", "services"),
    (r"\bsvc\b", "service"),
    (r"\bdvlpmnt\b", "development"),
    (r"\bdev\b", "development"),
    (r"\bcomm\b", "commission"),
    (r"\btech\b", "technology"),
    (r"\binfo\b", "information"),
    (r"\bmngmnt\b", "management"),
    (r"\bmgmt\b", "management"),
    (r"\bhra/dept of social services\b", "department of social services"),
    (r"\bdept of citywide admin svcs\b", "department of citywide administrative services"),
    (r"\bcitywide administrative services\b", "department of citywide administrative services"),
    (r"\bdesign and construction\b", "department of design and construction"),
    (r"\bparks and recreation\b", "department of parks and recreation"),
    (r"\benvironment protection\b", "department of environmental protection"),
    (r"\bhealth and mental hygiene\b", "department of health and mental hygiene"),
    (r"\bhomeless services\b", "department of homeless services"),
    (r"\bhousing preservation and development\b", "department of housing preservation and development"),
    (r"\bconsumer and worker protection\b", "department of consumer and worker protection"),
    (r"\bcity planning commission\b", "department of city planning"),
    (r"^city planning$", "department of city planning"),
    (r"^education$", "department of education"),
    (r"^department of education admin$", "department of education"),
    (r"^sanitation$", "department of sanitation"),
    (r"^transportation$", "department of transportation"),
    (r"^finance$", "department of finance"),
    (r"^buildings$", "department of buildings"),
    (r"^correction$", "department of correction"),
    (r"^records and information services$", "department of records and information services"),
    (r"^investigation$", "department of investigation"),
    (r"^probation$", "department of probation"),
    (r"^cultural affairs$", "department of cultural affairs"),
    (r"^small business services$", "department of small business services"),
    (r"^youth and community development$", "department of youth and community development"),
    (r"^aging$", "department for the aging"),
    (r"^department for the aging$", "department for the aging"),
    (r"^housing authority$", "new york city housing authority"),
    (r"^nyc housing authority$", "new york city housing authority"),
]


def normalize_agency(name: str) -> str:
    s = name.strip().lower()
    s = s.replace("'", "").replace(".", " ").replace("&", " and ")
    s = re.sub(r"\s*[-/]\s*", " ", s)
    s = re.sub(r"\s+", " ", s).strip()
    # Apply targeted prefix/abbreviation normalizations iteratively
    for pat, repl in ABBREV_REPLACEMENTS:
        s = re.sub(pat, repl, s)
    # Collapse common "nyc ..." or "new york city ..." prefixes where paired
    s = re.sub(r"\badmin\b", "administration", s)
    s = re.sub(r"\bcou\b", "county", s)
    s = re.sub(r"\bcty\b", "county", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s


def main():
    raw_counts = Counter()
    for chunk in pd.read_csv(
        "City_Record_Online.csv",
        usecols=["AgencyName"],
        dtype=str,
        keep_default_na=False,
        chunksize=50000,
        low_memory=False,
    ):
        raw_counts.update(chunk["AgencyName"].str.strip().value_counts().to_dict())

    groups = defaultdict(list)
    for raw, cnt in raw_counts.items():
        norm = normalize_agency(raw)
        groups[norm].append({"raw_name": raw, "count": cnt})

    collapsed_groups = []
    for norm, items in sorted(groups.items(), key=lambda x: -sum(i["count"] for i in x[1])):
        items_sorted = sorted(items, key=lambda x: -x["count"])
        collapsed_groups.append({
            "normalized_agency": norm,
            "variant_count": len(items_sorted),
            "total_notices": sum(i["count"] for i in items_sorted),
            "variants": items_sorted,
        })

    multi_variant = [g for g in collapsed_groups if g["variant_count"] > 1]
    out = {
        "raw_unique_agency_strings": len(raw_counts),
        "normalized_unique_agencies": len(groups),
        "reduction_count": len(raw_counts) - len(groups),
        "reduction_pct": round((len(raw_counts) - len(groups)) / len(raw_counts) * 100, 2),
        "multi_variant_groups_count": len(multi_variant),
        "top_25_multi_variant_groups": multi_variant[:25],
        "verdict": (
            f"CONFIRMED: {len(raw_counts)} raw AgencyName strings collapse into {len(groups)} normalized agencies "
            f"(-{len(raw_counts) - len(groups)} variants, {round((len(raw_counts) - len(groups)) / len(raw_counts) * 100, 2)}% reduction) "
            f"across {len(multi_variant)} multi-variant agency groups."
        ),
    }
    with open("outputs/test_5f_agency_norm.json", "w", encoding="utf-8") as f:
        json.dump(out, f, indent=2)

    # Save full mapping CSV for transparency
    map_rows = []
    for g in collapsed_groups:
        for v in g["variants"]:
            map_rows.append({
                "raw_agency_name": v["raw_name"],
                "normalized_agency": g["normalized_agency"],
                "notice_count": v["count"],
                "group_variant_count": g["variant_count"],
            })
    pd.DataFrame(map_rows).to_csv("outputs/cityrecord_agency_normalization_map.csv", index=False)
    print(out["verdict"])


if __name__ == "__main__":
    main()
