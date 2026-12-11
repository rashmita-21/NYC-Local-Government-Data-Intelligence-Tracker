"""Parse up to 5 downloaded NYC government PDFs with pdfplumber and attempt ULURP vs ZAP cross-check."""

import json
import os
import re
import pdfplumber
import pandas as pd

PDF_DIR = "downloaded_pdfs"
ULURP_RE = re.compile(r"\b([CNM]\s*\d{6}\s*[A-Z]{2,4})\b")
BSA_CASE_RE = re.compile(r"\b(\d{1,4}-\d{2}-(?:BZ|A|SOC))\b")
LPC_CASE_RE = re.compile(r"\b(LPC-\d{2}-\d{4,6}|LP-\d{4,5})\b")
ZAP_ID_RE = re.compile(r"\b(P\d{4}[XMQBKSI]\d{4})\b")


def find_zap_project_csv():
    for fname in os.listdir("."):
        low = fname.lower()
        if low.endswith(".csv") and "zap" in low and "bbl" not in low:
            return fname
    return None


def main():
    zap_proj_csv = find_zap_project_csv()
    pdf_files = sorted(
        [f for f in os.listdir(PDF_DIR) if f.lower().endswith(".pdf")]
    )[:5] if os.path.exists(PDF_DIR) else []

    rows = []
    pdf_summaries = []

    for fname in pdf_files:
        fpath = os.path.join(PDF_DIR, fname)
        ulurps = set()
        bsa_cases = set()
        lpc_cases = set()
        zap_ids = set()
        pages_count = 0
        total_chars = 0
        err = ""
        try:
            with pdfplumber.open(fpath) as pdf:
                pages_count = len(pdf.pages)
                for p in pdf.pages:
                    txt = p.extract_text() or ""
                    total_chars += len(txt)
                    ulurps.update(re.sub(r"\s+", " ", m.group(1)).strip() for m in ULURP_RE.finditer(txt))
                    bsa_cases.update(m.group(1) for m in BSA_CASE_RE.finditer(txt))
                    lpc_cases.update(m.group(1) for m in LPC_CASE_RE.finditer(txt))
                    zap_ids.update(m.group(1) for m in ZAP_ID_RE.finditer(txt))
        except Exception as exc:
            err = f"{type(exc).__name__}: {exc}"

        pdf_summaries.append({
            "filename": fname,
            "pages": pages_count,
            "extracted_chars": total_chars,
            "ulurp_numbers_found": sorted(ulurps),
            "bsa_cases_found": sorted(bsa_cases),
            "lpc_cases_found": sorted(lpc_cases),
            "zap_ids_found": sorted(zap_ids),
            "error": err,
        })

        for u in sorted(ulurps):
            rows.append({
                "pdf_file": fname,
                "identifier_type": "ULURP",
                "identifier": u,
                "zap_project_data_present": bool(zap_proj_csv),
                "match_status": "SKIPPED_MISSING_ZAP_PROJECT_DATA" if not zap_proj_csv else "PENDING",
                "notes": "ZAP Project Data CSV not present in workspace; CPC pages were JS-only so non-CPC PDFs were sampled",
            })
        for b in sorted(bsa_cases):
            rows.append({
                "pdf_file": fname,
                "identifier_type": "BSA_DOCKET",
                "identifier": b,
                "zap_project_data_present": bool(zap_proj_csv),
                "match_status": "NOT_APPLICABLE_BSA_DOCKET",
                "notes": "BSA docket number extracted from BSA public hearing PDF via pdfplumber",
            })
        for l in sorted(lpc_cases):
            rows.append({
                "pdf_file": fname,
                "identifier_type": "LPC_DOCKET",
                "identifier": l,
                "zap_project_data_present": bool(zap_proj_csv),
                "match_status": "NOT_APPLICABLE_LPC_DOCKET",
                "notes": "LPC docket number extracted from LPC hearing PDF via pdfplumber",
            })

    if not rows:
        rows.append({
            "pdf_file": "",
            "identifier_type": "NONE",
            "identifier": "",
            "zap_project_data_present": bool(zap_proj_csv),
            "match_status": "SKIPPED_MISSING_ZAP_PROJECT_DATA_AND_CPC_JS_ONLY",
            "notes": "CPC agenda pages are JS-only and ZAP Project Data CSV is missing",
        })

    pd.DataFrame(rows).to_csv("outputs/crosscheck_ulurp_zap.csv", index=False)

    summary = {
        "zap_project_data_csv_found": zap_proj_csv,
        "cpc_pdfs_collected": 0,
        "reason_no_cpc_pdfs": "NYC Department of City Planning calendar/commission pages load content via client-side JavaScript (content-loader.js); polite static HTTP scraping returned 0 doc links.",
        "other_official_pdfs_sampled_count": len(pdf_files),
        "pdf_parse_summaries": pdf_summaries,
        "total_ulurp_numbers_extracted": sum(len(x["ulurp_numbers_found"]) for x in pdf_summaries),
        "total_bsa_dockets_extracted": sum(len(x["bsa_cases_found"]) for x in pdf_summaries),
        "total_lpc_dockets_extracted": sum(len(x["lpc_cases_found"]) for x in pdf_summaries),
        "ulurp_vs_zap_match_rate": None,
        "status": "SKIPPED_ZAP_CROSSCHECK_MISSING_DATASET",
    }
    with open("outputs/crosscheck_ulurp_zap_summary.json", "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2)

    print("PDF/ULURP parse complete:", json.dumps({
        "pdfs_sampled": len(pdf_files),
        "ulurp_found": summary["total_ulurp_numbers_extracted"],
        "bsa_found": summary["total_bsa_dockets_extracted"],
        "lpc_found": summary["total_lpc_dockets_extracted"],
        "zap_csv": zap_proj_csv,
    }))


if __name__ == "__main__":
    main()
