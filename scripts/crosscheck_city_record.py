"""Cross-check and audit City_Record_Online.csv using chunked pandas reads."""

import json
import time
from collections import Counter, defaultdict
import pandas as pd

CHUNK_SIZE = 50000
PATH = "City_Record_Online.csv"


def main():
    t0 = time.time()
    agency_section_counts = Counter()
    section_counts = Counter()
    agency_counts = Counter()
    hearing_monthly = Counter()  # (agency_group, agency_name, yyyy_mm)
    cpc_bsa_agencies = Counter()

    request_ids_seen = set()
    duplicate_request_ids = []
    start_gt_end_by_section = Counter()
    total_by_section = Counter()
    missing_eventdate_in_hearings = 0
    total_hearings_section = 0
    missing_doclinks_in_hearings = 0
    sentinel_duedate_examples = []
    sentinel_duedate_count = 0
    start_dates_all = set()
    hearing_start_dates = set()
    monthly_total_counts = Counter()
    total_rows = 0

    usecols = [
        "RequestID",
        "StartDate",
        "EndDate",
        "AgencyName",
        "TypeOfNoticeDescription",
        "CategoryDescription",
        "ShortTitle",
        "SectionName",
        "DueDate",
        "DocumentLinks",
        "EventDate",
    ]

    reader = pd.read_csv(
        PATH,
        usecols=usecols,
        dtype=str,
        keep_default_na=False,
        chunksize=CHUNK_SIZE,
        low_memory=False,
    )

    for chunk in reader:
        total_rows += len(chunk)
        chunk["Start_dt"] = pd.to_datetime(chunk["StartDate"], errors="coerce", format="mixed")
        chunk["End_dt"] = pd.to_datetime(chunk["EndDate"], errors="coerce", format="mixed")
        chunk["Due_dt"] = pd.to_datetime(chunk["DueDate"], errors="coerce", format="mixed")

        # Duplicate RequestIDs
        for rid in chunk["RequestID"]:
            r = rid.strip()
            if r in request_ids_seen:
                if len(duplicate_request_ids) < 50:
                    duplicate_request_ids.append(r)
            else:
                request_ids_seen.add(r)

        # Agency & Section counts
        for ag, sec in zip(chunk["AgencyName"], chunk["SectionName"]):
            ag_s = ag.strip() or "<EMPTY>"
            sec_s = sec.strip() or "<EMPTY>"
            agency_section_counts[(ag_s, sec_s)] += 1
            section_counts[sec_s] += 1
            agency_counts[ag_s] += 1
            total_by_section[sec_s] += 1

        # StartDate > EndDate
        gt_mask = chunk["Start_dt"].notna() & chunk["End_dt"].notna() & (chunk["Start_dt"] > chunk["End_dt"])
        for sec in chunk.loc[gt_mask, "SectionName"]:
            start_gt_end_by_section[sec.strip() or "<EMPTY>"] += 1

        # Sentinel DueDate (> 2030 or < 2000)
        due_valid = chunk["Due_dt"].notna()
        if due_valid.any():
            bad_due = chunk.loc[due_valid & ((chunk["Due_dt"].dt.year > 2030) | (chunk["Due_dt"].dt.year < 2000))]
            sentinel_duedate_count += len(bad_due)
            for row in bad_due[["RequestID", "AgencyName", "SectionName", "StartDate", "DueDate"]].head(20).itertuples(index=False):
                if len(sentinel_duedate_examples) < 20:
                    sentinel_duedate_examples.append(row._asdict())

        # StartDate coverage
        valid_starts = chunk.loc[chunk["Start_dt"].notna(), "Start_dt"]
        start_dates_all.update(valid_starts.dt.strftime("%Y-%m-%d").tolist())
        monthly_total_counts.update(valid_starts.dt.strftime("%Y-%m").tolist())

        # Public hearings & City Planning / BSA notices
        is_hearing = (
            chunk["SectionName"].str.contains("Public Hearing", case=False, na=False)
            | chunk["TypeOfNoticeDescription"].str.contains("Public Hearing", case=False, na=False)
        )
        sec_pub_hearing = chunk["SectionName"].str.strip() == "Public Hearings and Meetings"
        total_hearings_section += int(sec_pub_hearing.sum())
        missing_eventdate_in_hearings += int((sec_pub_hearing & (chunk["EventDate"].str.strip() == "")).sum())
        missing_doclinks_in_hearings += int((sec_pub_hearing & (chunk["DocumentLinks"].str.strip() == "")).sum())
        hearing_start_dates.update(
            chunk.loc[sec_pub_hearing & chunk["Start_dt"].notna(), "Start_dt"].dt.strftime("%Y-%m-%d").tolist()
        )

        # Match City Planning & Board of Standards and Appeals
        ag_upper = chunk["AgencyName"].str.upper()
        is_cpc = ag_upper.str.contains("CITY PLANNING", na=False)
        is_bsa = ag_upper.str.contains("STANDARDS AND APPEALS", na=False) | ag_upper.str.fullmatch(r".*\bBSA\b.*", na=False)

        for idx in chunk.index[is_cpc | is_bsa]:
            ag_val = chunk.at[idx, "AgencyName"].strip()
            cpc_bsa_agencies[ag_val] += 1
            if is_hearing.at[idx]:
                grp = "City Planning" if is_cpc.at[idx] else "Board of Standards and Appeals"
                sdt = chunk.at[idx, "Start_dt"]
                ym = sdt.strftime("%Y-%m") if pd.notna(sdt) else "UNKNOWN"
                hearing_monthly[(grp, ag_val, ym)] += 1

    # Date coverage gaps analysis
    sorted_dates = sorted(pd.to_datetime(list(start_dates_all)))
    min_dt, max_dt = sorted_dates[0], sorted_dates[-1]
    all_months = pd.period_range(min_dt, max_dt, freq="M").astype(str).tolist()
    missing_months = [m for m in all_months if m not in monthly_total_counts]

    # Longest gaps > 5 days in StartDate (business/publication gaps)
    date_gaps = []
    for i in range(1, len(sorted_dates)):
        delta = (sorted_dates[i] - sorted_dates[i - 1]).days
        if delta > 5:
            date_gaps.append({
                "prev_date": sorted_dates[i - 1].strftime("%Y-%m-%d"),
                "next_date": sorted_dates[i].strftime("%Y-%m-%d"),
                "gap_days": int(delta),
            })
    date_gaps.sort(key=lambda x: x["gap_days"], reverse=True)

    # Check weekday gaps in recent period (2020-2026)
    bdays = pd.bdate_range(max(min_dt, pd.Timestamp("2020-01-01")), max_dt)
    missing_weekdays_2020_2026 = [d.strftime("%Y-%m-%d") for d in bdays if d.strftime("%Y-%m-%d") not in start_dates_all]

    # Write crosscheck_cityrecord_summary.csv (Agency x Section counts)
    rows_out = [
        {"AgencyName": ag, "SectionName": sec, "notice_count": cnt}
        for (ag, sec), cnt in agency_section_counts.most_common()
    ]
    pd.DataFrame(rows_out).to_csv("outputs/crosscheck_cityrecord_summary.csv", index=False)

    # Write CPC & BSA monthly public hearings CSV
    hm_rows = [
        {"agency_group": grp, "AgencyName": ag, "year_month": ym, "public_hearing_notices": cnt}
        for (grp, ag, ym), cnt in sorted(hearing_monthly.items(), key=lambda x: (x[0][0], x[0][2], x[0][1]))
    ]
    pd.DataFrame(hm_rows).to_csv("outputs/cityrecord_cpc_bsa_hearings_monthly.csv", index=False)

    # Detect potential agency naming variants (case-insensitive or punctuation variants)
    norm_ag_map = defaultdict(list)
    for ag, cnt in agency_counts.items():
        key = "".join(ch for ch in ag.lower() if ch.isalnum())
        norm_ag_map[key].append({"AgencyName": ag, "count": cnt})
    variant_groups = [v for v in norm_ag_map.values() if len(v) > 1]

    details = {
        "total_rows": total_rows,
        "unique_request_ids": len(request_ids_seen),
        "duplicate_request_id_count": total_rows - len(request_ids_seen),
        "duplicate_request_id_samples": duplicate_request_ids,
        "unique_agencies": len(agency_counts),
        "unique_sections": len(section_counts),
        "section_counts": dict(section_counts),
        "start_gt_end_total": sum(start_gt_end_by_section.values()),
        "start_gt_end_by_section": dict(start_gt_end_by_section),
        "public_hearings_section_rows": total_hearings_section,
        "public_hearings_missing_eventdate": missing_eventdate_in_hearings,
        "public_hearings_missing_doclinks": missing_doclinks_in_hearings,
        "sentinel_duedate_count": sentinel_duedate_count,
        "sentinel_duedate_examples": sentinel_duedate_examples,
        "cpc_bsa_agency_names_found": dict(cpc_bsa_agencies),
        "cpc_bsa_hearing_monthly_rows": len(hm_rows),
        "cpc_hearing_total": sum(v for (g, _, _), v in hearing_monthly.items() if g == "City Planning"),
        "bsa_hearing_total": sum(v for (g, _, _), v in hearing_monthly.items() if g == "Board of Standards and Appeals"),
        "date_coverage": {
            "min_start_date": min_dt.strftime("%Y-%m-%d"),
            "max_start_date": max_dt.strftime("%Y-%m-%d"),
            "distinct_start_dates": len(start_dates_all),
            "total_months_span": len(all_months),
            "missing_months_count": len(missing_months),
            "missing_months": missing_months,
            "gaps_gt_5_days_count": len(date_gaps),
            "top_10_longest_gaps": date_gaps[:10],
            "missing_weekdays_2020_2026_count": len(missing_weekdays_2020_2026),
            "missing_weekdays_2020_2026_sample": missing_weekdays_2020_2026[:25],
        },
        "agency_exact_alnum_variant_groups": variant_groups[:20],
        "elapsed_seconds": round(time.time() - t0, 2),
    }
    with open("outputs/crosscheck_cityrecord_details.json", "w", encoding="utf-8") as f:
        json.dump(details, f, indent=2)

    print("City Record audit complete:", json.dumps({
        "total_rows": total_rows,
        "dup_rids": details["duplicate_request_id_count"],
        "start_gt_end": details["start_gt_end_total"],
        "cpc_hearings": details["cpc_hearing_total"],
        "bsa_hearings": details["bsa_hearing_total"],
        "missing_months": len(missing_months),
    }))


if __name__ == "__main__":
    main()
