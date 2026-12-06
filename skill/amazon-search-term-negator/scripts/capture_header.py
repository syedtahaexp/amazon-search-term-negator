#!/usr/bin/env python3
"""Read the Sponsored Products header row from one downloaded bulk file, so every upload
file matches the account's own template. Run once during setup; store the printed value in
the account sheet: Settings > "Bulk file header".

Usage: python capture_header.py --bulk bulk.xlsx
"""
import argparse
import json
import sys
from pathlib import Path

import openpyxl

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import build_colmap, cell_text, find_sheet  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--bulk", required=True)
args = ap.parse_args()
wb = openpyxl.load_workbook(args.bulk, read_only=True, data_only=True)
ws = find_sheet(wb, "sponsored products", "campaign")
if ws is None:
    sys.exit("No 'Sponsored Products Campaigns' sheet. Download the bulk file in English with Sponsored Products data.")
header = None
for row in ws.iter_rows(values_only=True, max_row=15):
    cm = build_colmap(row)
    if {"entity", "operation", "campaign_id"} <= set(cm):
        header = [cell_text(h) for h in row if cell_text(h)]
        break
wb.close()
if not header:
    sys.exit("Header row not found.")
print(json.dumps({"bulk_file_header": " | ".join(header), "columns": len(header)}, indent=1))
