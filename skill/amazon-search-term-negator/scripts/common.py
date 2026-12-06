"""Shared helpers for reading Amazon Ads bulk files and search term reports.

Amazon renames and reorders columns from time to time, and adds suffixes such as
"(Informational only)" or "(Read only)". Everything here matches columns by a
normalised name so small header changes do not break the scripts.
"""
from __future__ import annotations

import csv
import re
from pathlib import Path

import openpyxl

# canonical key -> list of normalised header spellings that mean the same thing
ALIASES = {
    "product": ["product", "ad product", "advertising product"],
    "entity": ["entity", "record type"],
    "operation": ["operation"],
    "campaign_id": ["campaign id", "campaign identifier"],
    "ad_group_id": ["ad group id", "adgroup id"],
    "keyword_id": ["keyword id"],
    "product_targeting_id": ["product targeting id", "targeting id"],
    "portfolio_name": ["portfolio name", "portfolio"],
    "campaign_name": ["campaign name", "campaign"],
    "ad_group_name": ["ad group name", "ad group"],
    "state": ["state", "status"],
    "campaign_state": ["campaign state", "campaign status"],
    "ad_group_state": ["ad group state", "ad group status"],
    "targeting_type": ["targeting type", "campaign targeting type"],
    "sku": ["sku"],
    "asin": ["asin", "advertised asin"],
    "keyword_text": ["keyword text", "keyword"],
    "targeting": ["targeting"],
    "match_type": ["match type", "targeting match type", "keyword match type"],
    "pt_expression": ["product targeting expression"],
    "resolved_pt_expression": ["resolved product targeting expression"],
    "search_term": ["customer search term", "search term", "query"],
    "impressions": ["impressions"],
    "clicks": ["clicks"],
    "spend": ["spend", "cost", "total cost"],
    "sales": ["sales", "7 day total sales", "14 day total sales", "total sales", "30 day total sales"],
    "orders": ["orders", "purchases", "7 day total orders", "14 day total orders", "total orders",
               "30 day total orders"],
    "units": ["units", "units sold", "7 day total units", "14 day total units", "total units"],
    "date": ["date", "start date"],
    "account": ["advertiser account name", "advertiser account", "account name"],
}

_SUFFIX_RE = re.compile(r"\((informational only|read only|#|\$|.*currency.*)\)", re.I)


def norm_header(h) -> str:
    if h is None:
        return ""
    s = str(h).strip().lower()
    s = _SUFFIX_RE.sub("", s)
    s = s.replace("_", " ")
    s = re.sub(r"[^a-z0-9 ]+", " ", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s


def build_colmap(headers) -> dict[str, list[int]]:
    """Map canonical keys to every column index whose header matches an alias.
    Several columns can share a key (e.g. "Campaign Name" and
    "Campaign Name (Informational only)"); readers take the first non-empty one."""
    normed = [norm_header(h) for h in headers]
    out: dict[str, list[int]] = {}
    for key, aliases in ALIASES.items():
        idx = [i for i, n in enumerate(normed) if n in aliases]
        if idx:
            out[key] = idx
    return out


def cell_text(v) -> str:
    if v is None:
        return ""
    if isinstance(v, float):
        if v.is_integer():
            return str(int(v))
        return repr(v)
    s = str(v).strip()
    if s.startswith('="') and s.endswith('"') and len(s) >= 3:
        s = s[2:-1]
    return s


def id_text(v) -> str:
    """Amazon IDs must stay exact. Excel may hand them back as int, float or text."""
    if v is None:
        return ""
    if isinstance(v, bool):
        return ""
    if isinstance(v, int):
        return str(v)
    if isinstance(v, float):
        return str(int(round(v)))
    s = str(v).strip()
    m = re.fullmatch(r'=?"(.*)"', s)          # Excel-safe text form: ="123456789012345"
    if m:
        s = m.group(1).strip()
    if re.fullmatch(r"\d+(\.0+)?", s):
        return s.split(".")[0]
    if re.fullmatch(r"\d+(\.\d+)?[eE]\+?\d+", s):  # scientific notation from Excel
        return str(int(float(s)))
    return s


def num(v) -> float:
    if v is None or v == "":
        return 0.0
    if isinstance(v, (int, float)):
        return float(v)
    s = str(v).strip()
    s = re.sub(r"[^0-9.\-]", "", s.replace(",", ""))
    if s in ("", "-", ".", "-."):
        return 0.0
    try:
        return float(s)
    except ValueError:
        return 0.0


class Row(dict):
    """A data row addressed by canonical key; first non-empty matching column wins."""


def rows_from_values(values_iter, header_row_hint=None):
    """Turn an iterator of row tuples into (headers, colmap, list[Row]).
    Finds the header row by looking for one that maps several known keys."""
    buffered = []
    headers = None
    colmap = None
    for raw in values_iter:
        raw = list(raw)
        if headers is None:
            buffered.append(raw)
            cm = build_colmap(raw)
            if len(cm) >= 3 and ("campaign_name" in cm or "campaign_id" in cm):
                headers = raw
                colmap = cm
                buffered = []
            elif len(buffered) > 15:
                break
            continue
        if not any(c not in (None, "") for c in raw):
            continue
        r = Row()
        for key, idxs in colmap.items():
            val = None
            for i in idxs:
                if i < len(raw) and raw[i] not in (None, ""):
                    val = raw[i]
                    break
            r[key] = val
        yield_row = r
        buffered.append(yield_row)
    if headers is None:
        return None, None, []
    return headers, colmap, buffered


def read_sheet(ws):
    return rows_from_values(ws.iter_rows(values_only=True))


def read_table_file(path: Path):
    """Read a CSV / TSV / XLSX search term report (first sheet that has a header)."""
    path = Path(path)
    suffix = path.suffix.lower()
    if suffix in (".csv", ".tsv", ".txt"):
        with open(path, newline="", encoding="utf-8-sig", errors="replace") as f:
            sample = f.read(4096)
            f.seek(0)
            delim = "\t" if (suffix == ".tsv" or sample.count("\t") > sample.count(",")) else ","
            return rows_from_values(csv.reader(f, delimiter=delim))
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    try:
        for ws in wb.worksheets:
            headers, colmap, rows = read_sheet(ws)
            if headers and "search_term" in colmap:
                return headers, colmap, rows
        return None, None, []
    finally:
        wb.close()


def find_sheet(wb, *needles, exclude=()):
    for name in wb.sheetnames:
        low = name.lower()
        if all(n in low for n in needles) and not any(x in low for x in exclude):
            return wb[name]
    return None


ASIN_RE = re.compile(r"^b0[a-z0-9]{8}$", re.I)


def is_asin(term: str) -> bool:
    return bool(ASIN_RE.match(term.strip()))


def norm_term(t) -> str:
    return re.sub(r"\s+", " ", cell_text(t).lower()).strip()


def phrase_in(phrase: str, term: str) -> bool:
    """True if `phrase` appears in `term` as a whole-word sequence (Amazon phrase logic, roughly)."""
    p = phrase.split()
    t = term.split()
    if not p or len(p) > len(t):
        return False
    for i in range(len(t) - len(p) + 1):
        if t[i:i + len(p)] == p:
            return True
    return False


def norm_entity(e) -> str:
    return re.sub(r"\s+", " ", cell_text(e).lower())


def norm_match(m) -> str:
    s = re.sub(r"[^a-z]", "", cell_text(m).lower())
    return s  # e.g. negativeexact, negativephrase, exact, phrase, broad


# Sponsored Products bulksheet header used when no downloaded bulk file is available.
# setup captures the account's real header into the account sheet; this is the fallback.
DEFAULT_SP_HEADER = [
    "Product", "Entity", "Operation", "Campaign ID", "Ad Group ID", "Portfolio ID", "Ad ID", "Keyword ID",
    "Product Targeting ID", "Campaign Name", "Ad Group Name", "Campaign Name (Informational only)",
    "Ad Group Name (Informational only)", "Portfolio Name (Informational only)", "Start Date", "End Date",
    "Targeting Type", "State", "Campaign State (Informational only)", "Ad Group State (Informational only)",
    "Daily Budget", "SKU", "ASIN (Informational only)", "Eligibility Status (Informational only)",
    "Reason for Ineligibility (Informational only)", "Ad Group Default Bid", "Ad Group Default Bid (Informational only)",
    "Bid", "Keyword Text", "Native Language Keyword", "Native Language Locale", "Match Type", "Bidding Strategy",
    "Placement", "Percentage", "Product Targeting Expression",
    "Resolved Product Targeting Expression (Informational only)", "Impressions", "Clicks", "Click-through Rate",
    "Spend", "Sales", "Orders", "Units", "Conversion Rate", "ACOS", "CPC", "ROAS",
]

ASIN_ANY_RE = re.compile(r"(?<![A-Z0-9])(B0[A-Z0-9]{8})(?![A-Z0-9])")


def is_numeric_id(s: str) -> bool:
    return bool(re.fullmatch(r"\d{6,}", s or ""))
