"""Task 3d: Validate date parser on 30 random catalog documents against true dates derived from PDF text."""

import csv
import json
import os
import random
import re
import time
from datetime import datetime
from urllib.parse import urlparse
import pdfplumber
import pypdfium2
import pytesseract
import requests
from tracker import extract_doc_date

pytesseract.pytesseract.tesseract_cmd = r"C:\Program Files\Tesseract-OCR\tesseract.exe"
USER_AGENT = "NYC-Gov-Data-Intelligence-Tracker/1.1 (+public-interest-research; polite-2.5s-delay)"
VAL_PDF_DIR = "downloaded_pdfs/validation30"

MONTHS = "January|February|March|April|May|June|July|August|September|October|November|December"
TEXT_DATE_RE1 = re.compile(rf"\b({MONTHS})\s+(\d{{1,2}})(?:st|nd|rd|th)?,?\s+(20\d{{2}})\b", re.IGNORECASE)
TEXT_DATE_RE2 = re.compile(r"\b(\d{1,2})/(\d{1,2})/(20\d{2})\b")
TEXT_DATE_RE3 = re.compile(r"\b(20\d{2})-(\d{2})-(\d{2})\b")
MONTH_MAP = {
    "january": 1, "february": 2, "march": 3, "april": 4, "may": 5, "june": 6,
    "july": 7, "august": 8, "september": 9, "october": 10, "november": 11, "december": 12,
}


def derive_true_date_from_pdf(fpath: str) -> tuple[str, str, str]:
    """Read PDF pages (first 2 pages, with OCR fallback) and derive true date + precision + evidence snippet."""
    txt = ""
    with pdfplumber.open(fpath) as pdf:
        for p in pdf.pages[:2]:
            txt += "\n" + (p.extract_text() or "")
    if len(txt.strip()) < 40:
        pdoc = pypdfium2.PdfDocument(fpath)
        txt = ""
        for pi in range(min(2, len(pdoc))):
            img = pdoc[pi].render(scale=2).to_pil()
            txt += "\n" + pytesseract.image_to_string(img)

    # Check header/first 1200 chars for meeting/document date
    head = txt[:1500]
    m1 = TEXT_DATE_RE1.search(head)
    if m1:
        mo = MONTH_MAP[m1.group(1).lower()]
        d = int(m1.group(2))
        y = int(m1.group(3))
        try:
            return datetime(y, mo, d).strftime("%Y-%m-%d"), "day", m1.group(0)
        except ValueError:
            pass
    m2 = TEXT_DATE_RE2.search(head)
    if m2:
        try:
            return datetime(int(m2.group(3)), int(m2.group(1)), int(m2.group(2))).strftime("%Y-%m-%d"), "day", m2.group(0)
        except ValueError:
            pass
    m3 = TEXT_DATE_RE3.search(head)
    if m3:
        try:
            return datetime(int(m3.group(1)), int(m3.group(2)), int(m3.group(3))).strftime("%Y-%m-%d"), "day", m3.group(0)
        except ValueError:
            pass

    # Check for annual/multi-year schedule or undated guide
    if re.search(r"\b(202[2-7])\b", head) and any(k in head.lower() for k in ("calendar", "schedule", "district needs")):
        return "", "year", head[:80].replace("\n", " ")
    return "", "none", head[:80].replace("\n", " ")


def main():
    os.makedirs(VAL_PDF_DIR, exist_ok=True)
    with open("outputs/catalog.csv", newline="", encoding="utf-8") as f:
        rows = [r for r in csv.DictReader(f) if r["doc_type"] == "PDF"]

    rng = random.Random(42)
    sample = rng.sample(rows, min(30, len(rows)))

    session = requests.Session()
    session.headers.update({"User-Agent": USER_AGENT})

    results = []
    correct = 0
    for idx, item in enumerate(sample, 1):
        url = item["doc_url"]
        title = item["doc_title"]
        fname = f"{idx:02d}_{item['source_id']}__{os.path.basename(urlparse(url).path)}"
        # Check if already in downloaded_pdfs or downloaded_pdfs/cpc
        local_candidates = [
            os.path.join(VAL_PDF_DIR, fname),
            os.path.join("downloaded_pdfs", f"{item['source_id']}__{os.path.basename(urlparse(url).path)}"),
            os.path.join("downloaded_pdfs/cpc", os.path.basename(urlparse(url).path)),
        ]
        fpath = next((p for p in local_candidates if os.path.exists(p) and os.path.getsize(p) > 0), None)
        if not fpath:
            fpath = os.path.join(VAL_PDF_DIR, fname)
            time.sleep(2.5)
            r = session.get(url, timeout=30)
            if r.status_code == 200:
                with open(fpath, "wb") as pf:
                    pf.write(r.content)
            else:
                results.append({
                    "idx": idx,
                    "source_id": item["source_id"],
                    "doc_url": url,
                    "parsed_date": item["doc_date"],
                    "parsed_precision": item["date_precision"],
                    "true_date_from_pdf": "",
                    "true_precision": "error",
                    "evidence": f"HTTP {r.status_code}",
                    "is_correct": False,
                })
                continue

        true_date, true_prec, evidence = derive_true_date_from_pdf(fpath)
        parsed_date, parsed_prec = extract_doc_date(title, url)

        # Correct if exact day/month date matches, OR both agree doc has year-only / no date
        if true_prec in ("day", "month"):
            is_ok = (parsed_date == true_date)
        else:
            is_ok = (parsed_date == "")

        if is_ok:
            correct += 1

        results.append({
            "idx": idx,
            "source_id": item["source_id"],
            "doc_title": title[:80],
            "doc_url": url,
            "parsed_date": parsed_date,
            "parsed_precision": parsed_prec,
            "true_date_from_pdf": true_date,
            "true_precision": true_prec,
            "evidence": evidence.strip()[:100],
            "is_correct": is_ok,
        })
        print(f"  [{idx:02d}/30] parsed=({parsed_date or 'NONE'}, {parsed_prec}) true=({true_date or 'NONE'}, {true_prec}) ok={is_ok}")

    acc = round(correct / len(results) * 100, 2) if results else 0.0
    out = {
        "sample_size": len(results),
        "correct_count": correct,
        "accuracy_pct": acc,
        "target_90_pct_met": acc >= 90.0,
        "results": results,
    }
    with open("outputs/task3d_date_validation.json", "w", encoding="utf-8") as f:
        json.dump(out, f, indent=2)
    print(f"Date parser validation: {correct}/{len(results)} ({acc}%)")


if __name__ == "__main__":
    main()
