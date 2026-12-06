#!/usr/bin/env python3
"""Summarise campaign names in a search term report, to set up the naming convention.

Usage:
  python inspect_report.py --report report.csv [--sample 25]

Prints: number of campaigns, a sample of names (highest spend first), the most likely
delimiter, and for each position after splitting on it, the most common values. Use the
position whose values look like product codes as "Product code position" in the sheet.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import cell_text, num, read_table_file  # noqa: E402

DELIMS = ["|", " - ", "_", "-", "/", ":", ">", " "]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--report", required=True)
    ap.add_argument("--sample", type=int, default=25)
    args = ap.parse_args()

    headers, colmap, rows = read_table_file(args.report)
    if not headers:
        sys.exit("Could not read the report.")
    spend = defaultdict(float)
    product = {}
    for r in rows:
        name = cell_text(r.get("campaign_name"))
        if name:
            spend[name] += num(r.get("spend"))
            if r.get("product"):
                product[name] = cell_text(r.get("product"))
    names = sorted(spend, key=lambda n: -spend[n])

    scores = {}
    for d in DELIMS:
        parts = [len([p for p in n.split(d) if p.strip()]) for n in names]
        if not parts:
            continue
        common = Counter(parts).most_common(1)[0]
        scores[d] = (sum(1 for p in parts if p > 1) / len(parts), common[1] / len(parts), common[0])
    best = max(scores, key=lambda d: (scores[d][0] >= 0.8, scores[d][1], -DELIMS.index(d))) if scores else "|"

    positions = defaultdict(Counter)
    for n in names:
        for i, p in enumerate([p.strip() for p in n.split(best) if p.strip()], 1):
            positions[i][p] += 1
    pos_summary = {str(i): [f"{v} ({c})" for v, c in cnt.most_common(12)] for i, cnt in sorted(positions.items())}

    out = {
        "campaigns": len(names),
        "ad_products_seen": sorted(set(product.values())),
        "sample_names_by_spend": names[:args.sample],
        "likely_delimiter": best,
        "values_by_position": pos_summary,
        "hint": "Pick the position whose values are product codes / names. Products tab 'Product code' must use "
                "the same spelling. If names have no fixed structure, leave position blank and fill the Products "
                "tab 'Match tokens' column with words that identify each product in campaign names.",
    }
    print(json.dumps(out, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
