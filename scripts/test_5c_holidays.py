"""Task 5c: Classify missing weekdays in City Record (2020-2026) using holidays package."""

import json
from collections import Counter
import holidays
import pandas as pd


def main():
    start_dates = set()
    for chunk in pd.read_csv(
        "City_Record_Online.csv",
        usecols=["StartDate"],
        dtype=str,
        keep_default_na=False,
        chunksize=50000,
        low_memory=False,
    ):
        dt = pd.to_datetime(chunk["StartDate"], errors="coerce", format="mixed").dropna()
        start_dates.update(dt.dt.strftime("%Y-%m-%d").tolist())

    min_dt = pd.Timestamp("2020-01-01")
    max_dt = pd.Timestamp(max(start_dates))
    bdays = pd.bdate_range(min_dt, max_dt)
    missing = [d for d in bdays if d.strftime("%Y-%m-%d") not in start_dates]

    us_fed = holidays.country_holidays("US", years=range(2020, 2027))
    ny_state = holidays.country_holidays("US", subdiv="NY", years=range(2020, 2027))

    rows = []
    class_counts = Counter()
    non_holiday_dates = []

    for ts in missing:
        d = ts.date()
        d_str = d.strftime("%Y-%m-%d")
        fed_name = us_fed.get(d)
        ny_name = ny_state.get(d)

        if fed_name:
            cat = "US_Federal_Holiday"
            hname = fed_name
        elif ny_name:
            cat = "NY_State_Holiday"
            hname = ny_name
        else:
            cat = "Non_Holiday"
            hname = ""
            non_holiday_dates.append(d_str)

        class_counts[cat] += 1
        rows.append({
            "date": d_str,
            "weekday": ts.day_name(),
            "year": ts.year,
            "iso_week": int(ts.isocalendar().week),
            "category": cat,
            "holiday_name": hname,
        })

    # Inspect clustering of Non_Holiday dates
    non_hol_by_year = Counter(r["year"] for r in rows if r["category"] == "Non_Holiday")
    non_hol_by_month_day = Counter(r["date"][5:] for r in rows if r["category"] == "Non_Holiday")

    pd.DataFrame(rows).to_csv("outputs/missing_weekdays_classified.csv", index=False)

    chart_rows = [
        {
            "category": k,
            "count": v,
            "pct_of_missing_weekdays": round(v / len(missing) * 100, 4) if missing else 0.0,
        }
        for k, v in class_counts.most_common()
    ]
    pd.DataFrame(chart_rows).to_csv("outputs/charts/holiday_classification.csv", index=False)

    fed_n = class_counts["US_Federal_Holiday"]
    ny_n = class_counts["NY_State_Holiday"]
    non_n = class_counts["Non_Holiday"]
    explained = fed_n + ny_n
    verdict = (
        f"PARTLY EXPLAINED ({round(explained/len(missing)*100, 2)}% explained by US Federal [{fed_n}] + NY State [{ny_n}] holidays; "
        f"{round(non_n/len(missing)*100, 2)}% [{non_n}] non-holidays)."
        if non_n > 0
        else f"CONFIRMED: 100% ({explained}/{len(missing)}) of missing weekdays are US Federal ({fed_n}) or NY State ({ny_n}) holidays."
    )

    out = {
        "date_window": [min_dt.strftime("%Y-%m-%d"), max_dt.strftime("%Y-%m-%d")],
        "total_weekdays_in_window": len(bdays),
        "total_missing_weekdays": len(missing),
        "classification_counts": dict(class_counts),
        "non_holiday_dates": non_holiday_dates,
        "non_holiday_by_year": dict(non_hol_by_year),
        "non_holiday_by_mmdd": dict(non_hol_by_month_day),
        "sample_classified": rows[:25],
        "verdict": verdict,
    }
    with open("outputs/test_5c_holidays.json", "w", encoding="utf-8") as f:
        json.dump(out, f, indent=2)
    print(verdict)
    print("Non-holidays:", non_holiday_dates)


if __name__ == "__main__":
    main()
