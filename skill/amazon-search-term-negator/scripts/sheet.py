"""Read the account sheet tabs (exported to a folder) and map campaigns to products.

The folder holds one file per tab, as CSV (header row first) or as the JSON that the
Google Sheets get_values tool returns ({"values": [[...], ...]} or a bare list of rows):
  settings.(csv|json)          Setting | Value | Notes
  naming.(csv|json)            Setting | Value | Notes
  products.(csv|json)          Product code | ASIN | Product name | Product URL | What it is |
                               Key attributes | Who it is for | It is NOT | Match tokens | Notes
  rules.(csv|json)             Type | Term | Notes   (Type: Never negate / Always irrelevant / Competitor brand)
  recent_negations.(csv|json)  Date | Campaign ID | Ad group ID | Negative | Match | Level
Missing files are fine; everything degrades to "unknown".
"""
from __future__ import annotations

import csv
import json
import re
from pathlib import Path

from common import ASIN_ANY_RE, id_text, is_numeric_id, norm_term

TAB_FILES = ["settings", "naming", "products", "rules", "recent_negations"]


def _rows(folder: Path, name: str):
    for ext in (".json", ".csv"):
        p = folder / f"{name}{ext}"
        if not p.exists():
            continue
        if ext == ".json":
            data = json.loads(p.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                data = data.get("values", [])
            return [[("" if c is None else str(c)) for c in row] for row in data]
        with open(p, newline="", encoding="utf-8-sig") as f:
            return [row for row in csv.reader(f)]
    return []


def _key(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", (s or "").lower()).strip()


def _table(rows):
    """First row = header. Returns list of dicts keyed by normalised header."""
    if not rows:
        return []
    hdr = [_key(h) for h in rows[0]]
    out = []
    for r in rows[1:]:
        if not any(c.strip() for c in r):
            continue
        out.append({hdr[i]: (r[i].strip() if i < len(r) else "") for i in range(len(hdr))})
    return out


def _kv(rows):
    out = {}
    for d in _table(rows):
        k = d.get("setting") or ""
        if k:
            out[_key(k)] = d.get("value", "")
    return out


def load_sheet(folder) -> dict:
    folder = Path(folder) if folder else None
    if not folder or not folder.exists():
        return {"settings": {}, "naming": {}, "products": [], "rules": [], "recent": [], "loaded": False}
    settings = _kv(_rows(folder, "settings"))
    naming = _kv(_rows(folder, "naming"))
    products = []
    for d in _table(_rows(folder, "products")):
        def g(*names):
            for n in names:
                for k, v in d.items():
                    if k == n or k.startswith(n + " "):
                        if v:
                            return v
            return ""
        code = g("product code", "campaign key", "code")
        asin_cell = g("asin", "asins")
        asins = [a for a in ASIN_ANY_RE.findall(asin_cell.upper())]
        if not (code or asins):
            continue  # notes rows, blank rows
        codes = [c.strip() for c in re.split(r"[,;]", code) if c.strip()]
        tokens = [norm_term(t) for t in re.split(r"[,;]", g("match tokens")) if t.strip()]
        what = g("what it is")
        ptype = g("product type")
        products.append({
            "code": codes[0] if codes else "", "codes": codes, "asin": asins[0] if asins else "",
            "asins": asins, "name": g("product name", "product family", "name"), "url": g("product url", "url"),
            "what": (f"{ptype}: {what}" if ptype and what else (what or ptype)),
            "attributes": g("key attributes"), "relevant": g("relevant search themes", "relevant"),
            "who": g("who it is for", "who it s for", "who"),
            "not": g("it is not", "irrelevant", "not"), "tokens": tokens, "notes": g("notes"),
        })
    rules = []
    for d in _table(_rows(folder, "rules")):
        t = _key(d.get("type", ""))
        term = norm_term(d.get("term", ""))
        if term:
            rules.append({"type": t, "term": term, "notes": d.get("notes", "")})
    recent = []
    for d in _table(_rows(folder, "recent_negations")):
        raw_c, raw_a = (d.get("campaign id", "") or "").strip(), (d.get("ad group id", "") or "").strip()
        if re.search(r"[eE.,]", raw_c) or re.search(r"[eE.,]", raw_a):
            continue  # ID shown in scientific/rounded form by Sheets: unsafe, skip
        cid, agid = id_text(raw_c), id_text(raw_a)
        neg = (d.get("negative", "") or "").strip()
        if not (is_numeric_id(cid) and neg):
            continue  # skip rows whose IDs were mangled (e.g. 1.11E+14)
        recent.append({"date": d.get("date", ""), "campaign_id": cid,
                       "ad_group_id": agid if is_numeric_id(agid) else "",
                       "negative": neg, "match": (d.get("match", "") or "").lower(),
                       "level": (d.get("level", "") or "").lower()})
    return {"settings": settings, "naming": naming, "products": products, "rules": rules,
            "recent": recent, "loaded": True}


def setting(sheet, *names, default=""):
    for n in names:
        v = sheet["settings"].get(_key(n))
        if v not in (None, ""):
            return v
    return default


def protected_terms(sheet):
    return sorted({r["term"] for r in sheet["rules"] if r["type"].startswith("never")})


def rule_terms(sheet, prefix):
    return sorted({r["term"] for r in sheet["rules"] if r["type"].startswith(prefix)})


def sb_markers(sheet):
    raw = sheet["naming"].get(_key("Sponsored Brands markers"), "")
    return [m.strip().lower() for m in re.split(r"[,;]", raw) if m.strip()]


def skip_markers(sheet):
    raw = sheet["naming"].get(_key("Skip campaigns containing"), "")
    return [m.strip().lower() for m in re.split(r"[,;]", raw) if m.strip()]


def map_campaign(name: str, sheet) -> list[dict]:
    """Products a campaign advertises, from its name: ASIN in the name, the product-code
    position of the naming convention, then match tokens."""
    if not name:
        return []
    prods = sheet["products"]
    found = []

    def add(p):
        if p not in found:
            found.append(p)

    for asin in ASIN_ANY_RE.findall(name.upper()):
        for p in prods:
            if asin in p.get("asins", [p["asin"]]):
                add(p)
    nm = sheet["naming"]
    delim = nm.get(_key("Delimiter"), "")
    pos = nm.get(_key("Product code position"), "")
    if delim and pos.strip().isdigit():
        parts = [x.strip() for x in name.split(delim) if x.strip()]
        i = int(pos) - 1
        if 0 <= i < len(parts):
            val = parts[i].lower()
            toks = set(re.split(r"[^a-z0-9]+", val))
            for p in prods:
                for code in [c.lower() for c in p.get("codes", [p["code"]]) if c]:
                    if code == val or val.startswith(code + "_") or code in toks:
                        add(p)
                        break
    low = " " + re.sub(r"[^a-z0-9]+", " ", name.lower()) + " "
    for p in prods:
        for t in p["tokens"]:
            if t and f" {t} " in low:
                add(p)
    return found


def product_brief(p) -> str:
    bits = [f"**{p['code'] or p['asin']}**"]
    if p["asin"] and p["code"]:
        bits.append(f"({p['asin']})")
    if p["name"]:
        bits.append(f"- {p['name']}")
    line = " ".join(bits)
    det = []
    if p["what"]:
        det.append(f"is: {p['what']}")
    if p["attributes"]:
        det.append(f"attributes: {p['attributes']}")
    if p.get("relevant"):
        det.append(f"relevant searches: {p['relevant']}")
    if p["who"]:
        det.append(f"for: {p['who']}")
    if p["not"]:
        det.append(f"NOT: {p['not']}")
    if p["notes"]:
        det.append(f"notes: {p['notes']}")
    return line + ("  -  " + "; ".join(det) if det else "  -  (no details in the Products tab yet)")
