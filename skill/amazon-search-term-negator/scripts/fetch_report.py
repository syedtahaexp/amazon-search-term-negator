#!/usr/bin/env python3
"""Download the Amazon Ads report linked in a "Your report is ready" email.

Amazon's scheduled-report email has no attachment: it links to a CSV on S3 that stays valid
for 48 hours. Email security tools (Avanan, Microsoft Safe Links, Proofpoint, Google) and
Amazon's own click tracker wrap that link. This script unwraps it and downloads the file.

Usage:
  python fetch_report.py --url "<the Download report link, wrapped or not>" --out report.csv
  python fetch_report.py --html-file email.html --out report.csv     (if the HTML was saved)
  python fetch_report.py --check report.csv                           (only check columns)

Prints JSON: report_id, rows, columns, missing required / recommended columns.
Exit code 2 = download failed (expired or wrong link), 3 = required columns missing.
"""
from __future__ import annotations

import argparse
import csv
import gzip
import html
import json
import re
import shutil
import subprocess
import sys
import urllib.request
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import build_colmap  # noqa: E402

REQUIRED = {"campaign_id": "Campaign ID", "ad_group_id": "Ad group ID", "search_term": "Search term",
            "clicks": "Clicks", "spend": "Total cost (spend)", "orders": "Purchases (orders)"}
RECOMMENDED = {"product": "Ad product", "targeting": "Targeting", "match_type": "Match type",
               "campaign_name": "Campaign name", "ad_group_name": "Ad group name",
               "impressions": "Impressions", "sales": "Sales"}


def unwrap(url: str) -> str:
    u = html.unescape(url.strip().strip('"').strip("'"))
    for _ in range(8):
        if "avanan.click" in u and "___" in u:
            inner = u.split("___", 1)[1]
            inner = inner.rsplit("___", 1)[0] if "___" in inner else inner
            u = inner.replace("*", "%")          # Avanan writes %XX as *XX
            continue
        if "urldefense.com/v3/__" in u:
            inner = u.split("/v3/__", 1)[1].split("__;", 1)[0]
            u = inner
            continue
        host = urlparse(u).netloc.lower()
        if "safelinks.protection.outlook.com" in host:
            q = parse_qs(urlparse(u).query).get("url")
            if q:
                u = q[0]
                continue
        if host.endswith("google.com") and urlparse(u).path == "/url":
            q = parse_qs(urlparse(u).query).get("q") or parse_qs(urlparse(u).query).get("url")
            if q:
                u = q[0]
                continue
        if "/CL0/" in u:                       # Amazon click tracker: /CL0/<encoded url>/1/<id>/<sig>
            inner = u.split("/CL0/", 1)[1].split("/")[0]
            u = unquote(inner)
            continue
        break
    return u


def link_from_html(text: str) -> str | None:
    text = html.unescape(text)
    # 1) security tools often keep the original target in an attribute
    for attr in ("originalsrc", "data-saferedirecturl", "title"):
        for m in re.finditer(attr + r'="([^"]+)"', text):
            val = m.group(1).replace("Protected by Avanan: ", "")
            if "decorated-reports" in val or ("report" in val.lower() and ".csv" in val.lower()):
                return val
    # 2) any href that mentions the S3 report bucket or a csv
    for m in re.finditer(r'href="([^"]+)"', text):
        if "decorated-reports" in m.group(1) or "%2Fdecorated-reports" in m.group(1) \
                or "*2Fdecorated-reports" in m.group(1):
            return m.group(1)
    return None


def download(url: str, out: Path) -> tuple[int, str]:
    tmp = out.with_suffix(out.suffix + ".part")
    if shutil.which("curl"):
        p = subprocess.run(["curl", "-sS", "-L", "--max-time", "180", "-o", str(tmp), "-w", "%{http_code}", url],
                           capture_output=True, text=True)
        code = int(p.stdout.strip() or 0) if p.stdout.strip().isdigit() else 0
        err = p.stderr.strip()
    else:
        try:
            with urllib.request.urlopen(url, timeout=180) as r, open(tmp, "wb") as f:
                shutil.copyfileobj(r, f)
                code, err = r.status, ""
        except Exception as e:  # noqa: BLE001
            code, err = getattr(e, "code", 0), str(e)
    if code == 200 and tmp.exists() and tmp.stat().st_size > 0:
        raw = tmp.read_bytes()[:4]
        if raw[:2] == b"\x1f\x8b":
            with gzip.open(tmp, "rb") as g, open(out, "wb") as f:
                shutil.copyfileobj(g, f)
            tmp.unlink()
        else:
            if raw[:2] == b"PK" and out.suffix.lower() != ".xlsx":
                out = out.with_suffix(".xlsx")
            tmp.replace(out)
        return 200, str(out)
    if tmp.exists():
        body = tmp.read_text(errors="replace")[:300]
        tmp.unlink()
        err = (err + " " + body).strip()
    return code, err


def check(path: Path) -> dict:
    path = Path(path)
    if path.suffix.lower() == ".xlsx":
        import openpyxl
        wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
        ws = wb.worksheets[0]
        it = ws.iter_rows(values_only=True)
        header = [str(h or "") for h in next(it)]
        rows = sum(1 for _ in it)
        wb.close()
    else:
        with open(path, newline="", encoding="utf-8-sig", errors="replace") as f:
            rdr = csv.reader(f)
            header = next(rdr)
            rows = sum(1 for _ in rdr)
    cm = build_colmap(header)
    return {
        "file": str(path),
        "rows": rows,
        "columns": header,
        "missing_required": [v for k, v in REQUIRED.items() if k not in cm],
        "missing_recommended": [v for k, v in RECOMMENDED.items() if k not in cm],
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--url")
    ap.add_argument("--html-file")
    ap.add_argument("--out", default="report.csv")
    ap.add_argument("--check", help="Only check the columns of an existing report file")
    args = ap.parse_args()

    if args.check:
        res = check(Path(args.check))
        print(json.dumps(res, indent=1))
        sys.exit(3 if res["missing_required"] else 0)

    raw = args.url
    if not raw and args.html_file:
        raw = link_from_html(Path(args.html_file).read_text(errors="replace"))
        if not raw:
            sys.exit("No report link found in the email HTML.")
    if not raw:
        sys.exit("Pass --url or --html-file.")

    url = unwrap(raw)
    qs = parse_qs(urlparse(url).query)
    report_id = (qs.get("reportId") or [""])[0]
    expires = (qs.get("X-Amz-Date") or [""])[0]
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    code, info = download(url, out)
    if code != 200:
        # last resort: let the wrapper redirect us
        if url != raw:
            code, info = download(raw, out)
    if code != 200:
        print(json.dumps({"ok": False, "http_status": code, "error": info[:400], "unwrapped_url_host": urlparse(url).netloc,
                          "hint": "The link expires 48 hours after the email. 403 usually means expired or a "
                                  "copy error in the link; use the newest report email."}, indent=1))
        sys.exit(2)
    res = check(Path(info))
    res.update({"ok": True, "report_id": report_id, "link_signed_at": expires,
                "report_file_name": Path(urlparse(url).path).name})
    print(json.dumps(res, indent=1))
    if res["missing_required"]:
        sys.exit(3)


if __name__ == "__main__":
    main()
