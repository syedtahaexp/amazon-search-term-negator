#!/usr/bin/env python3
"""Build the account sheet as an .xlsx, ready to upload to Google Drive (converted to a
Google Sheet). One sheet per Amazon Ads account.

Usage:
  python make_sheet_template.py --account "Brand name" --email you@company.com
        [--report-name "Search Term Report - 30 Days"] --out "Search Term Negator - Brand.xlsx"

After upload, set this formula in 'Recent negations'!A2 (Google Sheets syntax):
  see RECENT_FORMULA below (printed when the script runs).
"""
import argparse
import json

import openpyxl
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.worksheet.datavalidation import DataValidation

# Tested in Google Sheets: dates appended via the API arrive as date numbers; ARRAYFORMULA is required.
RECENT_FORMULA = ("=IFERROR(FILTER('Negation log'!A2:F, 'Negation log'!B2:B<>\"\", "
                  "ARRAYFORMULA(IF(ISNUMBER('Negation log'!A2:A), 'Negation log'!A2:A, "
                  "IFERROR(DATEVALUE('Negation log'!A2:A), 0))) >= TODAY()-45), \"\")")

HEAD_FILL = PatternFill("solid", fgColor="1F2937")
HEAD_FONT = Font(bold=True, color="FFFFFF")
NOTE_FONT = Font(italic=True, color="6B7280")
AUTO_FILL = PatternFill("solid", fgColor="F3F4F6")


def header(ws, cols, widths):
    ws.append(cols)
    for i, c in enumerate(ws[1], 1):
        c.fill, c.font = HEAD_FILL, HEAD_FONT
        c.alignment = Alignment(vertical="center", wrap_text=True)
        ws.column_dimensions[c.column_letter].width = widths[i - 1]
    ws.freeze_panes = "A2"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--account", required=True)
    ap.add_argument("--email", default="")
    ap.add_argument("--report-name", default="Search Term Report")
    ap.add_argument("--out", required=True)
    args = ap.parse_args()

    wb = openpyxl.Workbook()
    st = wb.active
    st.title = "Start here"
    st.column_dimensions["A"].width = 110
    lines = [
        (f"Search Term Negator - {args.account}", Font(bold=True, size=14)),
        ("This sheet is the memory of the automation. Claude reads it on every run and writes the Negation log.", None),
        ("", None),
        ("Settings - who gets the results, thresholds, report name. Grey rows are filled automatically.", None),
        ("Naming convention - how your campaign names say which product a campaign advertises.", None),
        ("Products - one row per product: what it is and, most important, what it is NOT.", None),
        ("Rules - terms to never negate (brand), themes that are always irrelevant, competitor brands.", None),
        ("Negation log - every negative the automation has prepared. Do not edit IDs here.", None),
        ("Recent negations - last 45 days of the log (a formula). Used so the same term is not suggested twice.", None),
        ("", None),
        ("Do not rename tabs or the header row of any tab. Add rows freely.", Font(bold=True)),
        ("To stop a term being negated again, add it to Rules as 'Never negate'.", None),
    ]
    for text, font in lines:
        st.append([text])
        if font:
            st.cell(row=st.max_row, column=1).font = font

    s = wb.create_sheet("Settings")
    header(s, ["Setting", "Value", "Notes"], [34, 48, 70])
    rows = [
        ("Account name", args.account, ""),
        ("Amazon report name", args.report_name, "Exact report name shown in the 'Your report is ready' email subject"),
        ("Report sender", "no-reply@ads.amazon.com", ""),
        ("Send results to", args.email, "Email address that receives the upload file each run"),
        ("Default negative level", "campaign", "campaign or ad group"),
        ("Minimum clicks", 1, "Terms with fewer clicks are not judged"),
        ("Max terms per run", 1000, "Highest-spend terms first; the rest wait for the next run"),
        ("Negate competitor brand searches", "no", "yes / no / only outside competitor-targeting campaigns"),
        ("Competitor ASIN clicks threshold", 10, "Clicks with 0 orders before a competitor ASIN is negated"),
        ("Email when nothing to negate", "no", "yes / no"),
        ("Bulk file header", "", "Filled once at setup from a bulk file; keeps uploads matching your account template"),
        ("Last processed report ID", "", "Filled automatically"),
        ("Last run", "", "Filled automatically"),
    ]
    for r in rows:
        s.append(list(r))
    for row in s.iter_rows(min_row=2):
        row[2].font = NOTE_FONT
        row[1].alignment = Alignment(wrap_text=True)
        if row[0].value in ("Bulk file header", "Last processed report ID", "Last run"):
            for c in row:
                c.fill = AUTO_FILL
        row[1].number_format = "@"

    n = wb.create_sheet("Naming convention")
    header(n, ["Setting", "Value", "Notes"], [30, 60, 70])
    for r in [
        ("Example campaign name", "", "Paste one real campaign name"),
        ("Pattern", "", "In plain words, e.g. Brand-Product_ASIN-Strategy-AdType_Targeting-Match \"keyword\""),
        ("Delimiter", "", "Character between the parts, e.g. -  or  |  or  _"),
        ("Product code position", "", "Which part (1, 2, 3...) holds the product code. ASINs in the name are found automatically"),
        ("Sponsored Brands markers", "", "Text that marks SB campaigns, e.g. SB_, SBV_ (only needed if the report has no Ad product column)"),
        ("Skip campaigns containing", "", "Optional: text of campaigns to leave alone, e.g. [Research]"),
        ("Notes", "", "What your codes mean, e.g. CT = competitor targeting, RK = rank, SP_Z = auto. Tell the reviewer where competitor terms are intended"),
    ]:
        n.append(list(r))
    for row in n.iter_rows(min_row=2):
        row[2].font = NOTE_FONT
        row[1].number_format = "@"

    p = wb.create_sheet("Products")
    header(p, ["Product code", "ASIN", "Product name", "Product URL", "What it is", "Key attributes",
               "Who it is for", "It is NOT", "Match tokens", "Notes"], [16, 14, 30, 34, 44, 40, 28, 44, 24, 30])
    for col in ("A", "B"):
        for r in range(2, 400):
            p[f"{col}{r}"].number_format = "@"

    ru = wb.create_sheet("Rules")
    header(ru, ["Type", "Term", "Notes"], [22, 40, 60])
    dv = DataValidation(type="list", formula1='"Never negate,Always irrelevant,Competitor brand"', allow_blank=True)
    ru.add_data_validation(dv)
    dv.add("A2:A1000")

    lg = wb.create_sheet("Negation log")
    header(lg, ["Date", "Campaign ID", "Ad group ID", "Negative", "Match", "Level", "Campaign name",
                "Ad group name", "Search term", "Clicks", "Spend", "Reason", "Report ID"],
           [12, 18, 18, 32, 9, 10, 40, 30, 36, 8, 10, 50, 38])
    for col in ("B", "C"):
        for r in range(2, 3000):
            lg[f"{col}{r}"].number_format = "@"

    rc = wb.create_sheet("Recent negations")
    header(rc, ["Date", "Campaign ID", "Ad group ID", "Negative", "Match", "Level"], [12, 18, 18, 32, 9, 10])

    wb.save(args.out)
    print(json.dumps({"file": args.out, "recent_negations_formula_cell": "'Recent negations'!A2",
                      "recent_negations_formula": RECENT_FORMULA}, indent=1))


if __name__ == "__main__":
    main()
