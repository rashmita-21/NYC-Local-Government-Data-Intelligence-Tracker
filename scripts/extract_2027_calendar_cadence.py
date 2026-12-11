"""Extract scheduled 2027 BSA and LPC hearing dates from colored calendar cells and update cadence metrics."""

import json
from datetime import datetime
import numpy as np
import pandas as pd
import pdfplumber

MONTH_NAMES = [
    "JANUARY", "FEBRUARY", "MARCH", "APRIL",
    "MAY", "JUNE", "JULY", "AUGUST",
    "SEPTEMBER", "OCTOBER", "NOVEMBER", "DECEMBER",
]


def interval_stats(dates_sorted: list[datetime]) -> dict:
    if len(dates_sorted) < 2:
        return {"count": len(dates_sorted), "intervals_count": 0, "min_days": None, "p25_days": None, "median_days": None, "mean_days": None, "p75_days": None, "max_days": None}
    diffs = [(dates_sorted[i] - dates_sorted[i - 1]).days for i in range(1, len(dates_sorted))]
    arr = np.array(diffs, dtype=np.int64)
    return {
        "count": len(dates_sorted),
        "intervals_count": len(diffs),
        "min_days": int(arr.min()),
        "p25_days": float(np.percentile(arr, 25)),
        "median_days": float(np.median(arr)),
        "mean_days": round(float(arr.mean()), 2),
        "p75_days": float(np.percentile(arr, 75)),
        "max_days": int(arr.max()),
        "all_intervals_days": diffs,
    }


def extract_calendar_dates(pdf_path: str, target_color, year: int = 2027) -> list[datetime]:
    with pdfplumber.open(pdf_path) as pdf:
        pg = pdf.pages[0]
        words = pg.extract_words()
        # Locate month headers
        months = []
        for w in words:
            up = w["text"].upper()
            if up in MONTH_NAMES:
                months.append({
                    "month": MONTH_NAMES.index(up) + 1,
                    "cx": (w["x0"] + w["x1"]) / 2,
                    "top": w["top"],
                })
        # Find unique rectangles of target_color
        seen_rects = set()
        target_rects = []
        for r in pg.rects:
            if r.get("non_stroking_color") == target_color:
                key = (round(r["x0"], 1), round(r["top"], 1), round(r["x1"], 1), round(r["bottom"], 1))
                if key not in seen_rects:
                    seen_rects.add(key)
                    target_rects.append(r)

        dates = set()
        for r in target_rects:
            # Find digit word centered inside rect
            rx0, rtop, rx1, rbot = r["x0"] - 1, r["top"] - 1, r["x1"] + 1, r["bottom"] + 1
            day_words = [
                w for w in words
                if w["text"].isdigit() and 1 <= int(w["text"]) <= 31
                and w["x0"] >= rx0 and w["x1"] <= rx1 and w["top"] >= rtop and w["bottom"] <= rbot
            ]
            if not day_words:
                continue
            day_num = int(day_words[0]["text"])
            rcx = (r["x0"] + r["x1"]) / 2
            # Nearest month header above this rect
            above = [m for m in months if m["top"] < r["top"]]
            if not above:
                continue
            # Prefer closest horizontal within same row band
            best_m = min(above, key=lambda m: (r["top"] - m["top"]) + abs(rcx - m["cx"]) * 1.5)
            try:
                dates.add(datetime(year, best_m["month"], day_num))
            except ValueError:
                pass
        return sorted(dates)


def main():
    bsa_dates = extract_calendar_dates(
        "downloaded_pdfs/bsa_upcoming__2027_bsa_public_hearing_calendar.pdf",
        (0.746, 0.863, 0.957),
        2027,
    )
    lpc_dates = extract_calendar_dates(
        "downloaded_pdfs/lpc_hearings__2027-lpc-calendar.pdf",
        (0.753, 0.0, 0.0),
        2027,
    )
    print(f"BSA 2027 hearing dates: {len(bsa_dates)} -> {[d.strftime('%Y-%m-%d') for d in bsa_dates[:8]]}...")
    print(f"LPC 2027 hearing dates: {len(lpc_dates)} -> {[d.strftime('%Y-%m-%d') for d in lpc_dates[:8]]}...")

    with open("outputs/crosscheck_ulurp_zap_summary.json", encoding="utf-8") as f:
        ulurp = json.load(f)

    ulurp["cadence"]["bsa_2027_calendar_dates"] = interval_stats(bsa_dates)
    ulurp["cadence"]["lpc_2027_calendar_dates"] = interval_stats(lpc_dates)
    with open("outputs/crosscheck_ulurp_zap_summary.json", "w", encoding="utf-8") as f:
        json.dump(ulurp, f, indent=2)

    interval_rows = []
    for label, st in [
        ("CPC_confirmed_2024_2026_meetings", ulurp["cadence"]["cpc_confirmed_2024_2026"]),
        ("BSA_posted_docs", ulurp["cadence"]["bsa_posted_doc_dates"]),
        ("BSA_2027_calendar", ulurp["cadence"]["bsa_2027_calendar_dates"]),
        ("LPC_posted_docs", ulurp["cadence"]["lpc_posted_doc_dates"]),
        ("LPC_2027_calendar", ulurp["cadence"]["lpc_2027_calendar_dates"]),
    ]:
        interval_rows.append({
            "series": label,
            "dates_count": st["count"],
            "intervals_count": st["intervals_count"],
            "min_days": st["min_days"],
            "p25_days": st["p25_days"],
            "median_days": st["median_days"],
            "mean_days": st["mean_days"],
            "p75_days": st["p75_days"],
            "max_days": st["max_days"],
        })
    pd.DataFrame(interval_rows).to_csv("outputs/charts/meeting_interval_distribution.csv", index=False)
    print("BSA 2027 cadence:", {k: v for k, v in ulurp["cadence"]["bsa_2027_calendar_dates"].items() if k != "all_intervals_days"})
    print("LPC 2027 cadence:", {k: v for k, v in ulurp["cadence"]["lpc_2027_calendar_dates"].items() if k != "all_intervals_days"})


if __name__ == "__main__":
    main()
