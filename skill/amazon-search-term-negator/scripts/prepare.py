#!/usr/bin/env python3
"""Step 1: read search term data and build review packs for Claude to judge.

Two ways in:
  Automated (email + account sheet):
    python prepare.py --report report.csv --sheet run/sheet --out run
  Manual (bulk file downloaded from Amazon Ads):
    python prepare.py --bulk bulk.xlsx [--str search_term_report.csv] [--sheet run/sheet] --out run

--report is a search term report that carries Campaign ID and Ad group ID columns (Amazon's
unified Reporting, e.g. the scheduled email). No bulk file is needed with it.

Options: --min-clicks N (default: sheet setting or 1), --min-spend X, --max-terms N,
         --include-converting, --pack-size N (default 300)

Writes to the run folder:
  run_state.json     everything build_bulk.py needs (IDs, existing negatives, header row, rules)
  candidates.csv     every search term considered, with metrics and flags
  review_pack_NN.md  grouped lists with product context, for relevance review
  ngrams.csv, advertised_asins.csv, prepare_summary.json
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
from collections import defaultdict
from datetime import date
from pathlib import Path

import openpyxl

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import (DEFAULT_SP_HEADER, cell_text, find_sheet, id_text, is_asin, norm_entity,  # noqa: E402
                    norm_match, norm_term, num, phrase_in, read_sheet, read_table_file)
from sheet import (load_sheet, map_campaign, product_brief, protected_terms, rule_terms,  # noqa: E402
                   sb_markers, setting, skip_markers)


# ----------------------------------------------------------------------------- bulk file
def load_structure(ws):
    headers, colmap, rows = read_sheet(ws)
    if not headers:
        sys.exit("Could not find the header row in the 'Sponsored Products Campaigns' sheet.")
    s = empty_struct()
    s["header"] = [cell_text(h) for h in headers]
    for r in rows:
        ent = norm_entity(r.get("entity"))
        if not ent:
            continue
        s["spellings"]["entity"].setdefault(ent, cell_text(r.get("entity")))
        if r.get("product") and not s["spellings"]["product"]:
            s["spellings"]["product"] = cell_text(r.get("product"))
        st = cell_text(r.get("state"))
        if st:
            s["spellings"]["state"].setdefault(st.lower(), st)
        mt = cell_text(r.get("match_type"))
        if mt:
            s["spellings"]["match"].setdefault(norm_match(mt), mt)
        cid, agid, state = id_text(r.get("campaign_id")), id_text(r.get("ad_group_id")), st.lower()
        if ent == "campaign":
            s["campaigns"][cid] = {"name": cell_text(r.get("campaign_name")), "state": state,
                                   "targeting_type": cell_text(r.get("targeting_type")).lower()}
        elif ent == "ad group":
            s["ad_groups"][agid] = {"name": cell_text(r.get("ad_group_name")), "campaign_id": cid, "state": state}
        elif ent == "product ad" and state != "archived":
            s["products"][agid].append({"asin": cell_text(r.get("asin")).upper(), "sku": cell_text(r.get("sku"))})
        elif ent == "keyword" and state != "archived":
            s["keywords"][cid].append({"text": norm_term(r.get("keyword_text")), "ad_group_id": agid,
                                       "spend": num(r.get("spend")), "orders": num(r.get("orders"))})
        elif ent in ("negative keyword", "campaign negative keyword") and state != "archived":
            s["neg_kw"].append({"campaign_id": cid, "ad_group_id": agid if ent == "negative keyword" else "",
                                "text": norm_term(r.get("keyword_text")), "match": norm_match(r.get("match_type"))})
        elif ent in ("negative product targeting", "campaign negative product targeting") and state != "archived":
            expr = cell_text(r.get("pt_expression")) or cell_text(r.get("resolved_pt_expression"))
            if "asin" in expr.lower():
                s["neg_asin"].append({"campaign_id": cid,
                                      "ad_group_id": agid if ent == "negative product targeting" else "",
                                      "asin": expr.split("=")[-1].strip().strip('"').upper()})
        if cid and cid not in s["campaigns"] and r.get("campaign_name"):
            s["campaigns"][cid] = {"name": cell_text(r.get("campaign_name")), "state": "", "targeting_type": ""}
        if agid and agid not in s["ad_groups"] and r.get("ad_group_name"):
            s["ad_groups"][agid] = {"name": cell_text(r.get("ad_group_name")), "campaign_id": cid, "state": ""}
    return s


def empty_struct():
    return {"header": None, "campaigns": {}, "ad_groups": {}, "products": defaultdict(list),
            "keywords": defaultdict(list), "neg_kw": [], "neg_asin": [],
            "spellings": {"entity": {}, "match": {}, "state": {}, "product": None}}


def term_rows(rows, struct=None):
    """Normalise search term rows from a bulk tab or a report."""
    by_cname, by_ag = {}, {}
    if struct:
        by_cname = {v["name"].lower(): k for k, v in struct["campaigns"].items() if v["name"]}
        by_ag = {(v["campaign_id"], v["name"].lower()): k for k, v in struct["ad_groups"].items() if v["name"]}
    out = []
    for r in rows:
        term = norm_term(r.get("search_term"))
        if not term:
            continue
        cname, agname = cell_text(r.get("campaign_name")), cell_text(r.get("ad_group_name"))
        cid = id_text(r.get("campaign_id")) or by_cname.get(cname.lower(), "")
        agid = id_text(r.get("ad_group_id")) or by_ag.get((cid, agname.lower()), "")
        trig = cell_text(r.get("keyword_text")) or cell_text(r.get("targeting")) \
            or cell_text(r.get("pt_expression")) or cell_text(r.get("resolved_pt_expression"))
        mt = cell_text(r.get("match_type"))
        out.append({
            "campaign_id": cid, "ad_group_id": agid, "campaign_name": cname, "ad_group_name": agname,
            "ad_product": cell_text(r.get("product")).lower(),
            "account": cell_text(r.get("account")),
            "trig_text": norm_term(trig), "trig_match": norm_match(mt),
            "triggered_by": (trig + (f" [{mt}]" if mt and mt != "-" else "")).strip(),
            "term": term, "impressions": num(r.get("impressions")), "clicks": num(r.get("clicks")),
            "spend": num(r.get("spend")), "sales": num(r.get("sales")), "orders": num(r.get("orders")),
        })
    return out


def aggregate(rows):
    agg = {}
    for t in rows:
        key = (t["campaign_id"] or "?" + t["campaign_name"], t["ad_group_id"] or "?" + t["ad_group_name"], t["term"])
        a = agg.get(key)
        if not a:
            a = dict(t)
            a["triggered_by"] = [t["triggered_by"]] if t["triggered_by"] else []
            agg[key] = a
            continue
        for m in ("impressions", "clicks", "spend", "sales", "orders"):
            a[m] += t[m]
        if t["triggered_by"] and t["triggered_by"] not in a["triggered_by"]:
            a["triggered_by"].append(t["triggered_by"])
    return list(agg.values())


def ad_type(t, markers):
    p = t.get("ad_product", "")
    if p:
        if "brand" in p or p.startswith("sb"):
            return "SB"
        if "display" in p or p.startswith("sd"):
            return "SD"
        return "SP"
    name = t["campaign_name"].lower()
    if markers and any(m in name for m in markers):
        return "SB"
    return "SP"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--report", help="Search term report with Campaign ID / Ad group ID columns (.csv/.xlsx)")
    ap.add_argument("--bulk", help="Amazon Ads bulk file (.xlsx)")
    ap.add_argument("--str", dest="str_report", help="Search term report to use with --bulk (names or IDs)")
    ap.add_argument("--sheet", help="Folder with the account sheet tabs (see sheet.py)")
    ap.add_argument("--out", default="negator_run")
    ap.add_argument("--min-clicks", type=float)
    ap.add_argument("--min-spend", type=float, default=0)
    ap.add_argument("--max-terms", type=int, default=0)
    ap.add_argument("--include-converting", action="store_true")
    ap.add_argument("--pack-size", type=int, default=300)
    args = ap.parse_args()
    if not (args.report or args.bulk):
        sys.exit("Pass --report (automated) or --bulk (manual).")

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    sheet = load_sheet(args.sheet)
    min_clicks = args.min_clicks if args.min_clicks is not None else num(setting(sheet, "Minimum clicks") or 1) or 1
    if not args.max_terms:
        args.max_terms = int(num(setting(sheet, "Max terms per run")) or 0)
    markers = sb_markers(sheet)
    skips = skip_markers(sheet)
    warnings = []

    # ---- structure + terms
    sb_raw = []
    if args.bulk:
        wb = openpyxl.load_workbook(args.bulk, read_only=True, data_only=True)
        sp_ws = find_sheet(wb, "sponsored products", "campaign")
        if sp_ws is None:
            sys.exit("No 'Sponsored Products Campaigns' sheet found. Download the bulk file with Sponsored "
                     "Products data ticked, in English.")
        struct = load_structure(sp_ws)
        sp_sheet_name = sp_ws.title
        src_path = args.report or args.str_report
        if src_path:
            _, _, rows = read_table_file(src_path)
            terms_all = term_rows(rows, struct)
            source = f"report: {Path(src_path).name} (structure from bulk file)"
        else:
            st_ws = find_sheet(wb, "sp", "search term") or find_sheet(wb, "sponsored products", "search term")
            if st_ws is None:
                sys.exit("This bulk file has no 'SP Search Term Report' tab. Download it again with "
                         "'Sponsored Products search term data' ticked, or pass --report.")
            terms_all = term_rows(read_sheet(st_ws)[2])
            source = f"bulk file tab: {st_ws.title}"
        sb_ws = find_sheet(wb, "sb", "search term") or find_sheet(wb, "sponsored brands", "search term")
        if sb_ws is not None:
            sb_raw = term_rows(read_sheet(sb_ws)[2])
            for t in sb_raw:
                t["ad_product"] = "sponsored brands"
        wb.close()
    else:
        struct = empty_struct()
        sp_sheet_name = "Sponsored Products Campaigns"
        headers, colmap, rows = read_table_file(args.report)
        if not headers:
            sys.exit(f"Could not read {args.report}.")
        for need in ("campaign_id", "ad_group_id", "search_term"):
            if need not in colmap:
                sys.exit(f"The report has no '{need.replace('_', ' ')}' column. Add Campaign ID, Ad group ID and "
                         "Search term to the report in Amazon Ads > Reporting.")
        terms_all = term_rows(rows)
        source = f"report: {Path(args.report).name}"
        if "product" not in colmap:
            warnings.append("Report has no 'Ad product' column; " +
                            ("Sponsored Brands campaigns detected by naming markers." if markers else
                             "all rows treated as Sponsored Products. Add 'Ad product' to the report."))
        if "targeting" not in colmap and "keyword_text" not in colmap:
            warnings.append("Report has no 'Targeting' column, so the tool cannot see your own keywords. "
                            "Add Targeting and Match type to the report.")
        for t in terms_all:
            if t["campaign_id"]:
                struct["campaigns"].setdefault(t["campaign_id"], {"name": t["campaign_name"], "state": "",
                                                                  "targeting_type": ""})
            if t["ad_group_id"]:
                struct["ad_groups"].setdefault(t["ad_group_id"], {"name": t["ad_group_name"],
                                                                  "campaign_id": t["campaign_id"], "state": ""})
            if t["trig_text"] and t["trig_match"] in ("exact", "phrase", "broad"):
                kws = struct["keywords"][t["campaign_id"]]
                if not any(k["text"] == t["trig_text"] for k in kws):
                    kws.append({"text": t["trig_text"], "ad_group_id": t["ad_group_id"], "spend": 0, "orders": 0})

    # header for the upload file: bulk file > account sheet > default
    header_src = "bulk file"
    if not struct["header"]:
        hdr = setting(sheet, "Bulk file header")
        if hdr and "|" in hdr:
            struct["header"] = [h.strip() for h in hdr.split("|")]
            header_src = "account sheet"
        else:
            struct["header"] = list(DEFAULT_SP_HEADER)
            header_src = "default template"

    # existing negatives: bulk file + negation log (recent)
    for n in sheet["recent"]:
        lvl_ag = n["ad_group_id"] if n["level"].startswith("ad") else ""
        if n["match"] == "asin" or n["negative"].lower().startswith("asin"):
            struct["neg_asin"].append({"campaign_id": n["campaign_id"], "ad_group_id": n["ad_group_id"],
                                       "asin": n["negative"].split("=")[-1].strip().strip('"').upper()})
        else:
            struct["neg_kw"].append({"campaign_id": n["campaign_id"], "ad_group_id": lvl_ag,
                                     "text": norm_term(n["negative"]),
                                     "match": "negativephrase" if n["match"].startswith("phrase") else "negativeexact"})
    idx = {"exact": defaultdict(set), "phrase": defaultdict(set), "asin": defaultdict(set)}
    for n in struct["neg_kw"]:
        idx["exact" if n["match"].endswith("exact") else "phrase"][(n["campaign_id"], n["ad_group_id"])].add(n["text"])
    for n in struct["neg_asin"]:
        idx["asin"][(n["campaign_id"], n["ad_group_id"])].add(n["asin"])

    def already(c):
        cid, agid, term = c["campaign_id"], c["ad_group_id"], c["term"]
        if is_asin(term):
            return term.upper() in idx["asin"].get((cid, agid), set()) or term.upper() in idx["asin"].get((cid, ""), set())
        for scope in ((cid, ""), (cid, agid)):
            if term in idx["exact"].get(scope, set()):
                return True
            if any(phrase_in(p, term) for p in idx["phrase"].get(scope, set())):
                return True
        return False

    # ---- campaign -> products
    camp_products = {}
    for cid, c in struct["campaigns"].items():
        camp_products[cid] = map_campaign(c["name"], sheet) if sheet["loaded"] else []

    # ---- classify rows
    stats = defaultdict(int)
    sp_terms, sb_terms_all = [], []
    for t in aggregate(terms_all) + aggregate(sb_raw):
        typ = ad_type(t, markers)
        t["ad_type"] = typ
        name_low = t["campaign_name"].lower()
        if skips and any(m in name_low for m in skips):
            stats["skipped_by_naming_rule"] += 1
            continue
        if typ == "SD":
            stats["sponsored_display_ignored"] += 1
            continue
        (sb_terms_all if typ == "SB" else sp_terms).append(t)

    considered = []
    for c in sp_terms:
        camp = struct["campaigns"].get(c["campaign_id"], {})
        ag = struct["ad_groups"].get(c["ad_group_id"], {})
        c["campaign_name"] = c["campaign_name"] or camp.get("name", "")
        c["ad_group_name"] = c["ad_group_name"] or ag.get("name", "")
        c["targeting_type"] = camp.get("targeting_type", "")
        c["is_asin"] = is_asin(c["term"])
        c["mapped"] = bool(c["campaign_id"] and c["ad_group_id"])
        if camp.get("state") == "archived" or ag.get("state") == "archived":
            stats["archived"] += 1
            continue
        if already(c):
            stats["already_negated"] += 1
            continue
        considered.append(c)

    considered.sort(key=lambda x: (-x["spend"], -x["clicks"]))
    review, converting = [], []
    for i, c in enumerate(considered, 1):
        c["id"] = f"T{i:05d}"
        if c["orders"] > 0:
            converting.append(c)
        if c["clicks"] < min_clicks or c["spend"] < args.min_spend:
            stats["below_threshold"] += 1
            continue
        if c["orders"] > 0 and not args.include_converting:
            stats["converting_skipped"] += 1
            continue
        review.append(c)
    eligible_spend = sum(c["spend"] for c in review)
    capped = 0
    if args.max_terms and len(review) > args.max_terms:
        capped = len(review) - args.max_terms
        review = review[:args.max_terms]

    sb_review = []
    for i, c in enumerate(sorted(sb_terms_all, key=lambda x: -x["spend"]), 1):
        c["id"] = f"S{i:05d}"
        c["is_asin"] = is_asin(c["term"])
        if c["clicks"] >= min_clicks and c["spend"] >= args.min_spend and c["orders"] == 0:
            sb_review.append(c)
    if args.max_terms and len(sb_review) > max(50, args.max_terms // 5):
        sb_review = sb_review[:max(50, args.max_terms // 5)]

    # ---- run_state
    protected = protected_terms(sheet)
    own_asin_names = {}
    for pr in sheet["products"]:
        for a in pr.get("asins", [pr["asin"]]):
            if a:
                own_asin_names[a] = pr["name"] or pr["code"]
    for pl in struct["products"].values():
        for pa in pl:
            if pa["asin"]:
                own_asin_names.setdefault(pa["asin"], "advertised product")
    asin_threshold = num(setting(sheet, "Competitor ASIN clicks threshold", "Negate competitor ASINs after")) or 10
    state = {
        "created": date.today().isoformat(),
        "bulk_file": Path(args.bulk).name if args.bulk else "",
        "source": source,
        "sp_sheet_name": sp_sheet_name,
        "header": struct["header"],
        "header_source": header_src,
        "spellings": struct["spellings"],
        "campaigns": struct["campaigns"],
        "ad_groups": struct["ad_groups"],
        "products": struct["products"],
        "keywords": struct["keywords"],
        "neg_kw": struct["neg_kw"],
        "neg_asin": struct["neg_asin"],
        "terms": {c["id"]: c for c in considered},
        "sb_terms": {c["id"]: c for c in sb_review},
        "protected": protected,
        "own_asins": own_asin_names,
        "asin_clicks_threshold": asin_threshold,
        "default_level": "adgroup" if setting(sheet, "Default negative level").lower().startswith("ad") else "campaign",
        "thresholds": {"min_clicks": min_clicks, "min_spend": args.min_spend},
    }
    (out / "run_state.json").write_text(json.dumps(state, indent=1, default=list))

    in_review = {c["id"] for c in review}
    with open(out / "candidates.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["id", "campaign", "ad_group", "search_term", "impressions", "clicks", "spend", "orders",
                    "sales", "is_asin", "in_review", "triggered_by"])
        for c in considered:
            w.writerow([c["id"], c["campaign_name"], c["ad_group_name"], c["term"], int(c["impressions"]),
                        int(c["clicks"]), round(c["spend"], 2), int(c["orders"]), round(c["sales"], 2),
                        c["is_asin"], c["id"] in in_review, " | ".join(c["triggered_by"][:3])])

    # ---- n-gram hints
    stop = {"with", "for", "and", "the", "of", "a", "an", "in", "to", "on", "oz", "ml", "pack", "set", "by",
            "from", "x", "inch", "lb", "lbs", "kg", "cm", "mm"}
    blocked_grams = set(stop)
    for src in [c["term"] for c in converting] + [k["text"] for kws in struct["keywords"].values() for k in kws]:
        w = src.split()
        blocked_grams.update(w)
        blocked_grams.update(" ".join(w[i:i + 2]) for i in range(len(w) - 1))
    for p in protected:
        blocked_grams.add(p)
    gram_spend, gram_terms = defaultdict(float), defaultdict(set)
    for c in review:
        if c["is_asin"]:
            continue
        w = c["term"].split()
        for g in set(w) | {" ".join(w[i:i + 2]) for i in range(len(w) - 1)}:
            gram_spend[g] += c["spend"]
            gram_terms[g].add(c["term"])
    ngrams = sorted([(g, gram_spend[g], len(gram_terms[g])) for g in gram_spend
                     if len(gram_terms[g]) >= 2 and g not in blocked_grams and len(g) > 2], key=lambda x: -x[1])
    with open(out / "ngrams.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["word_or_pair", "spend", "terms"])
        for g, spv, n in ngrams:
            w.writerow([g, round(spv, 2), n])

    # ---- review packs
    for old in out.glob("review_pack_*.md"):
        old.unlink()
    groups = defaultdict(list)
    for c in review:
        groups[(c["campaign_id"], c["ad_group_id"])].append(c)
    ordered = sorted(groups.items(), key=lambda kv: -sum(x["spend"] for x in kv[1]))
    packs, cur, cur_n = [], [], 0
    for key, items in ordered:
        if cur and cur_n + len(items) > args.pack_size:
            packs.append(cur)
            cur, cur_n = [], 0
        cur.append((key, items))
        cur_n += len(items)
    if cur:
        packs.append(cur)
    if sb_review:
        packs.append([(("SB", "SB"), sb_review)])

    def cell(x):
        return str(x).replace("|", "/").replace("\n", " ")

    def kw_summary(cid, agid):
        kws = struct["keywords"].get(cid, [])
        mine = [k for k in kws if k["ad_group_id"] == agid] or kws
        mine = sorted(mine, key=lambda k: (-k["orders"], -k["spend"]))
        seen, outl = set(), []
        for k in mine:
            if k["text"] and k["text"] not in seen:
                seen.add(k["text"])
                outl.append(k["text"])
            if len(outl) >= 15:
                break
        return outl

    conv_by_ag = defaultdict(list)
    for c in converting:
        conv_by_ag[(c["campaign_id"], c["ad_group_id"])].append(c)

    settings_lines = []
    for label, names in [("Default level", ["Default negative level"]),
                         ("Negate competitor brand searches", ["Negate competitor brand searches"]),
                         ("Negate competitor ASINs after (clicks, 0 orders)", ["Competitor ASIN clicks threshold",
                                                                               "Negate competitor ASINs after"])]:
        v = setting(sheet, *names)
        if v:
            settings_lines.append(f"{label}: {v}")
    naming_notes = sheet["naming"].get("notes", "") or sheet["naming"].get("code meanings", "")
    always = rule_terms(sheet, "always")
    competitors = rule_terms(sheet, "competitor")

    for pi, pack in enumerate(packs, 1):
        n_terms = sum(len(items) for _, items in pack)
        lines = [f"# Review pack {pi} of {len(packs)} - {n_terms} search terms", "",
                 "Judge each term against the products advertised in ITS campaign/ad group. Only list NEGATE and "
                 "WATCH rows in the decisions file; anything left out is kept. ASINs marked OWN are the account's "
                 f"own products and are never negated. Competitor ASINs need {int(asin_threshold)}+ clicks and 0 "
                 "orders.", ""]
        if sheet["loaded"]:
            lines.append("## Account rules")
            if protected:
                lines.append(f"Never negate (any term containing): {', '.join(protected)}")
            if always:
                lines.append(f"Always irrelevant themes: {', '.join(always)}")
            if competitors:
                lines.append(f"Competitor brands: {', '.join(competitors)}")
            lines += settings_lines
            if naming_notes:
                lines.append(f"Naming convention notes: {naming_notes}")
            lines.append("")
            # products used in this pack
            prods = []
            for (cid, _), _items in pack:
                for p in camp_products.get(cid, []):
                    if p not in prods:
                        prods.append(p)
            if prods:
                lines.append("## Products in this pack")
                lines += [f"- {product_brief(p)}" for p in prods]
                lines.append("")
        if pi == 1 and ngrams:
            lines += ["Recurring words/pairs in 0-order terms that are not in any converting term, targeted keyword "
                      "or protected term (possible phrase negatives, only if clearly irrelevant):",
                      ", ".join(f"{g} (${spv:.2f}, {n} terms)" for g, spv, n in ngrams[:20]), ""]
        for (cid, agid), items in pack:
            if cid == "SB":
                lines += ["## Sponsored Brands search terms (0 orders) - decisions here go to a manual-action list", "",
                          "| id | campaign | search term | clicks | spend |", "|---|---|---|---|---|"]
                for c in items:
                    lines.append(f"| {c['id']} | {cell(c['campaign_name'])} | {cell(c['term'])} | "
                                 f"{int(c['clicks'])} | {c['spend']:.2f} |")
                lines.append("")
                continue
            camp = struct["campaigns"].get(cid, {})
            ag = struct["ad_groups"].get(agid, {})
            cname = camp.get("name") or items[0]["campaign_name"]
            agname = ag.get("name") or items[0]["ad_group_name"]
            ttype = camp.get("targeting_type") or ""
            lines.append(f"## Campaign: {cell(cname)}  -  ad group: {cell(agname)}" + (f"  -  {ttype}" if ttype else ""))
            if not items[0]["mapped"]:
                lines.append("NOT MAPPED TO IDs: these terms cannot be negated (campaign missing from the data).")
            mapped = camp_products.get(cid, [])
            bulk_prods = struct["products"].get(agid, [])
            if mapped:
                lines.append("Advertises: " + ", ".join(p["code"] or p["asin"] for p in mapped))
            elif bulk_prods:
                lines.append("Advertises: " + ", ".join(sorted({p["asin"] or p["sku"] for p in bulk_prods})))
            else:
                lines.append("Advertises: UNKNOWN (no product matched by the naming convention; use the campaign "
                             "name and targets, and prefer WATCH over NEGATE)")
            kws = kw_summary(cid, agid)
            if kws:
                lines.append(f"Targets: {', '.join(kws)}")
            conv = sorted(conv_by_ag.get((cid, agid), []), key=lambda c: -c["orders"])[:10]
            if conv:
                lines.append("Converting terms (orders): " + ", ".join(f"{c['term']} ({int(c['orders'])})" for c in conv))
            lines += ["", "| id | search term | clicks | spend | triggered by |", "|---|---|---|---|---|"]
            for c in items:
                term_txt = cell(c['term'])
                if c["is_asin"] and c["term"].upper() in own_asin_names:
                    term_txt += f" (OWN: {own_asin_names[c['term'].upper()]})"
                lines.append(f"| {c['id']} | {term_txt} | {int(c['clicks'])} | {c['spend']:.2f} | "
                             f"{cell('; '.join(c['triggered_by'][:2]))} |")
            lines.append("")
        (out / f"review_pack_{pi:02d}.md").write_text("\n".join(lines))

    # advertised ASINs (bulk) or campaign mapping coverage (report)
    unmapped_camps = sorted({c["campaign_name"] for c in review if not camp_products.get(c["campaign_id"])})
    with open(out / "advertised_asins.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["asin_or_campaign", "source"])
        asins = sorted({p["asin"] for pl in struct["products"].values() for p in pl if p["asin"]})
        for a in asins:
            w.writerow([a, "bulk file product ads"])
        for n in unmapped_camps:
            w.writerow([n, "campaign with no product matched in the account sheet"])

    summary = {
        "source": source,
        "upload_header_from": header_src,
        "account_sheet_loaded": sheet["loaded"],
        "products_in_sheet": len(sheet["products"]),
        "campaigns": len(struct["campaigns"]),
        "advertiser_accounts": sorted({t.get("account", "") for t in sp_terms if t.get("account")}),
        "campaigns_in_review_without_product_match": len(unmapped_camps),
        "existing_negatives_known": len(struct["neg_kw"]) + len(struct["neg_asin"]),
        "search_terms_total": len(sp_terms) + len(sb_terms_all),
        "skipped_already_negated": stats["already_negated"],
        "skipped_archived": stats["archived"],
        "skipped_by_naming_rule": stats["skipped_by_naming_rule"],
        "sponsored_display_ignored": stats["sponsored_display_ignored"],
        "skipped_below_threshold": stats["below_threshold"],
        "skipped_converting": stats["converting_skipped"],
        "min_clicks": min_clicks,
        "sp_terms_to_review": len(review),
        "sp_spend_in_review": round(sum(c["spend"] for c in review), 2),
        "terms_left_out_by_max_terms": capped,
        "share_of_eligible_spend_in_review": round(100 * sum(c["spend"] for c in review) / eligible_spend, 1)
        if eligible_spend else 100.0,
        "sb_terms_to_review": len(sb_review),
        "unmapped_terms": sum(1 for c in review if not c["mapped"]),
        "review_pack_count": len(packs),
        "warnings": warnings,
        "run_folder": str(out),
    }
    (out / "prepare_summary.json").write_text(json.dumps(summary, indent=1))
    print(json.dumps(summary, indent=1))


if __name__ == "__main__":
    main()
