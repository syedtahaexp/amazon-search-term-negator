#!/usr/bin/env python3
"""Step 3: turn relevance decisions into an Amazon bulk upload file + a review report.

Usage:
  python build_bulk.py --run run --decisions run/decisions.csv [--out-dir out]
                       [--report-id ID] [--profile account_profile.md] [--level campaign|adgroup]
                       [--allow-converting]

Protected terms and the default level come from the account sheet (via prepare.py) when it
was loaded; --profile and --level add to / override them.

decisions.csv columns (header required; only NEGATE and WATCH rows are needed):
  id, decision, match, level, negate_text, reason
    id           T00001 (Sponsored Products) or S00001 (Sponsored Brands) from the review packs
    decision     NEGATE | WATCH | KEEP
    match        exact (default) | phrase
    level        campaign (default) | adgroup        (ASIN terms are always ad group level)
    negate_text  optional, for phrase: the 1-4 word root to block, must appear in the term
    reason       short, plain-English reason (shown in the review report)
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import sys
from collections import defaultdict
from datetime import date
from pathlib import Path

import openpyxl
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import build_colmap, is_asin, norm_header, norm_term, phrase_in  # noqa: E402

DEFAULT_SPELL = {
    "product": "Sponsored Products",
    "campaign negative keyword": "Campaign Negative Keyword",
    "negative keyword": "Negative Keyword",
    "negative product targeting": "Negative Product Targeting",
    "negativeexact": "negativeExact",
    "negativephrase": "negativePhrase",
    "enabled": "enabled",
}


def load_protected(profile_path):
    """Read bullet items under a heading that mentions 'never negate' or 'protected'."""
    if not profile_path:
        return []
    terms, active = [], False
    for line in Path(profile_path).read_text(encoding="utf-8", errors="replace").splitlines():
        s = line.strip()
        if s.startswith("#"):
            low = s.lower()
            active = ("never negate" in low) or ("protected" in low) or ("brand terms" in low)
            continue
        if active and s[:1] in ("-", "*", "•"):
            item = s[1:].strip()
            if item.startswith("[") or item.lower().startswith(("e.g", "example")):
                continue
            for part in item.split(","):
                p = norm_term(part.strip().strip('"').strip("'"))
                if p and not p.startswith("("):
                    terms.append(p)
    return sorted(set(terms))


def read_decisions(paths):
    rows = []
    for p in paths:
        with open(p, newline="", encoding="utf-8-sig") as f:
            rdr = csv.DictReader(f)
            for r in rdr:
                extra = r.pop(None, None)          # unquoted commas in the reason column
                if extra:
                    r["reason"] = ", ".join([r.get("reason") or ""] + [str(x) for x in extra]).strip(", ")
                r = {(k or "").strip().lower(): (v or "").strip() for k, v in r.items()}
                if r.get("id"):
                    rows.append(r)
    return rows


def write_bulk(path, negs, header, need, info_c, info_ag, id_cols, state_txt, product_txt, spell, st):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = st.get("sp_sheet_name") or "Sponsored Products Campaigns"
    ws.append(header)
    for c in ws[1]:
        c.font = Font(bold=True)
    for n in negs:
        row = [None] * len(header)
        row[need["product"]] = product_txt
        row[need["operation"]] = "Create"
        row[need["campaign_id"]] = n["campaign_id"]
        row[need["state"]] = state_txt
        if n["kind"] == "asin":
            row[need["entity"]] = spell("negative product targeting")
            row[need["ad_group_id"]] = n["ad_group_id"]
            row[need["pt_expression"]] = f'asin="{n["text"]}"'
        else:
            if n["level"] == "campaign":
                row[need["entity"]] = spell("campaign negative keyword")
            else:
                row[need["entity"]] = spell("negative keyword")
                row[need["ad_group_id"]] = n["ad_group_id"]
            row[need["keyword_text"]] = n["text"]
            row[need["match_type"]] = spell("negativeexact" if n["match"] == "exact" else "negativephrase")
        if info_c is not None:
            row[info_c] = n["campaign_name"]
        if info_ag is not None and (n["kind"] == "asin" or n["level"] == "adgroup"):
            row[info_ag] = n["ad_group_name"]
        ws.append(row)
    for r in ws.iter_rows(min_row=2):
        for i in id_cols:
            r[i].number_format = "@"
            if r[i].value is not None:
                r[i].value = str(r[i].value)
    ws.freeze_panes = "A2"
    for i, h in enumerate(header, 1):
        ws.column_dimensions[get_column_letter(i)].width = max(10, min(40, len(str(h)) + 2))
    wb.save(path)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", default="negator_run")
    ap.add_argument("--decisions", nargs="+", required=True)
    ap.add_argument("--profile")
    ap.add_argument("--level", choices=["campaign", "adgroup"],
                    help="Default level for keyword negatives when a decision row leaves it blank "
                         "(default: account sheet setting, else campaign)")
    ap.add_argument("--report-id", default="", help="Report ID, written to the negation log rows")
    ap.add_argument("--allow-converting", action="store_true",
                    help="Allow negating terms that have orders (off by default)")
    ap.add_argument("--out-dir", default=".")
    ap.add_argument("--label", default=date.today().isoformat())
    args = ap.parse_args()

    run = Path(args.run)
    st = json.loads((run / "run_state.json").read_text())
    terms, sb_terms = st["terms"], st.get("sb_terms", {})
    campaigns, ad_groups = st["campaigns"], st["ad_groups"]
    sp = st["spellings"]
    protected = sorted(set(load_protected(args.profile)) | set(st.get("protected", [])))
    args.level = args.level or st.get("default_level") or "campaign"

    # existing negatives
    ex_exact, ex_phrase, ex_asin = defaultdict(set), defaultdict(set), defaultdict(set)
    for n in st["neg_kw"]:
        (ex_exact if n["match"].endswith("exact") else ex_phrase)[(n["campaign_id"], n["ad_group_id"])].add(n["text"])
    for n in st["neg_asin"]:
        ex_asin[(n["campaign_id"], n["ad_group_id"])].add(n["asin"])

    # positive keywords + converting terms per campaign (for safety checks)
    pos_kw = defaultdict(set)
    for cid, kws in st["keywords"].items():
        for k in kws:
            if k["text"]:
                pos_kw[cid].add(k["text"])
    conv_terms = defaultdict(set)
    camp_terms = defaultdict(set)
    for t in terms.values():
        camp_terms[t["campaign_id"]].add(t["term"])
        if t["orders"] > 0:
            conv_terms[t["campaign_id"]].add(t["term"])

    def spell(key):
        return (sp["entity"].get(key) or sp["match"].get(key) or sp["state"].get(key)
                or DEFAULT_SPELL.get(key, key))

    product_txt = sp.get("product") or DEFAULT_SPELL["product"]
    if "brand" in product_txt.lower() or "display" in product_txt.lower():
        product_txt = DEFAULT_SPELL["product"]

    decisions = read_decisions(args.decisions)
    negations, watch, blocked, sb_manual, unknown = [], [], [], [], []
    seen_keys = set()

    for d in decisions:
        dec = d.get("decision", "").upper()
        tid = d["id"].upper()
        if dec not in ("NEGATE", "WATCH"):
            continue
        if tid.startswith("S"):
            t = sb_terms.get(tid)
            if not t:
                unknown.append(tid)
                continue
            if dec == "NEGATE":
                sb_manual.append({**t, "reason": d.get("reason", ""),
                                  "match": "ASIN" if t.get("is_asin") else ("phrase" if d.get("match", "").lower() == "phrase" else "exact"),
                                  "negate_text": norm_term(d.get("negate_text")) or t["term"]})
            else:
                watch.append({**t, "reason": d.get("reason", ""), "ad_type": "SB"})
            continue
        t = terms.get(tid)
        if not t:
            unknown.append(tid)
            continue
        if dec == "WATCH":
            watch.append({**t, "reason": d.get("reason", ""), "ad_type": "SP"})
            continue

        cid, agid, term = t["campaign_id"], t["ad_group_id"], t["term"]
        reason = d.get("reason", "")

        def block(why):
            blocked.append({**t, "reason": reason, "blocked_because": why})

        if not t.get("mapped", bool(cid and agid)):
            block("Campaign/ad group not found in the bulk file (download a fresh bulk file)")
            continue
        if t["orders"] > 0 and not args.allow_converting:
            block(f"Term has {int(t['orders'])} order(s) - review bids instead, or rerun with --allow-converting")
            continue
        hit = next((p for p in protected if phrase_in(p, term)), None)
        if hit:
            block(f"Contains protected term '{hit}' from the account profile")
            continue

        if t["is_asin"]:
            asin = term.upper()
            own = st.get("own_asins", {})
            if asin in own:
                block(f"Your own product ASIN ({own[asin]}); negating it is a strategy call, not relevance")
                continue
            thr = st.get("asin_clicks_threshold", 10)
            if t["clicks"] < thr and not args.allow_converting:
                block(f"Competitor ASIN below the {int(thr)}-click threshold")
                continue
            if asin in ex_asin.get((cid, agid), set()) or asin in ex_asin.get((cid, ""), set()):
                block("Already negated")
                continue
            key = ("asin", cid, agid, asin)
            if key in seen_keys:
                continue
            seen_keys.add(key)
            negations.append({**t, "kind": "asin", "level": "adgroup", "match": "ASIN",
                              "text": asin, "reason": reason, "note": ""})
            continue

        match = "phrase" if d.get("match", "").lower().startswith("phrase") else "exact"
        level = (d.get("level") or args.level).lower().replace(" ", "").replace("_", "")
        level = "adgroup" if level.startswith("ad") else "campaign"
        text = norm_term(d.get("negate_text")) if match == "phrase" and d.get("negate_text") else term
        note = ""

        if match == "phrase":
            if not phrase_in(text, term):
                block(f"Phrase root '{text}' is not in the search term")
                continue
            if len(text.split()) > 4:
                match, text, note = "exact", term, "Phrase root over 4 words; switched to exact"
            else:
                clash = next((k for k in pos_kw.get(cid, ()) if phrase_in(text, k)), None) or \
                    next((c for c in conv_terms.get(cid, ()) if phrase_in(text, c)), None) or \
                    next((c for c in camp_terms.get(cid, ()) if phrase_in(text, c)
                          and any(phrase_in(p, c) for p in protected)), None)
                if clash:
                    match, text = "exact", term
                    note = f"Phrase root would also block '{clash}'; switched to exact"

        if match == "exact":
            if text in pos_kw.get(cid, set()):
                block("You target this exact keyword in the campaign")
                continue
            if len(text.split()) > 10 or len(text) > 80:
                block("Too long for a negative exact (Amazon max 10 words / 80 characters)")
                continue

        scope_ag = agid if level == "adgroup" else ""
        ex = ex_exact if match == "exact" else ex_phrase
        if text in ex.get((cid, scope_ag), set()) or text in ex.get((cid, ""), set()):
            block("Already negated")
            continue
        key = ("kw", cid, scope_ag, text, match)
        # campaign-level row already covers ad-group rows for the same text
        if key in seen_keys or ("kw", cid, "", text, match) in seen_keys:
            continue
        seen_keys.add(key)
        negations.append({**t, "kind": "kw", "level": level, "match": match, "text": text,
                          "reason": reason, "note": note})

    # drop ad-group rows that a campaign-level row for the same text now covers
    camp_keys = {(n["campaign_id"], n["text"], n["match"]) for n in negations if n["kind"] == "kw" and n["level"] == "campaign"}
    negations = [n for n in negations if not (n["kind"] == "kw" and n["level"] == "adgroup"
                                              and (n["campaign_id"], n["text"], n["match"]) in camp_keys)]

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    bulk_path = out_dir / f"Negations Bulk Upload {args.label}.xlsx"
    review_path = out_dir / f"Negations Review {args.label}.xlsx"

    # ---------------- bulk upload file ----------------
    header = st["header"]
    cm = build_colmap(header)

    def col(key, informational=None):
        idxs = cm.get(key, [])
        if informational is True:
            idxs = [i for i in idxs if "informational" in header[i].lower()]
        elif informational is False:
            idxs = [i for i in idxs if "informational" not in header[i].lower()
                    and "read only" not in header[i].lower()]
        return idxs[0] if idxs else None

    need = {"product": col("product"), "entity": col("entity"), "operation": col("operation"),
            "campaign_id": col("campaign_id"), "ad_group_id": col("ad_group_id"),
            "state": col("state", informational=False), "keyword_text": col("keyword_text", informational=False),
            "match_type": col("match_type"), "pt_expression": col("pt_expression", informational=False)}
    missing = [k for k, v in need.items() if v is None]
    if missing:
        sys.exit(f"The bulk file header is missing columns: {missing}. Is the console set to English?")
    info_c = col("campaign_name", informational=True)
    info_ag = col("ad_group_name", informational=True)

    id_cols = {need["campaign_id"], need["ad_group_id"]}
    state_txt = spell("enabled")
    accounts = sorted({n.get("account", "") for n in negations})
    multi = len([a for a in accounts if a]) > 1
    bulk_paths = []
    for acct in (accounts or [""]):
        acct_negs = [n for n in negations if n.get("account", "") == acct]
        safe = re.sub(r"[^A-Za-z0-9 ._-]+", "", acct).strip()
        path = out_dir / (f"Negations Bulk Upload {args.label} - {safe}.xlsx" if multi and safe else bulk_path.name)
        write_bulk(path, acct_negs, header, need, info_c, info_ag, id_cols, state_txt, product_txt, spell, st)
        bulk_paths.append(path)
    bulk_path = bulk_paths[0]

    # ---------------- review report ----------------
    # ---------------- review report ----------------
    head_fill = PatternFill("solid", fgColor="1F2937")
    head_font = Font(bold=True, color="FFFFFF")

    def sheet(wb2, title, cols, rows, widths=None):
        w = wb2.create_sheet(title)
        w.append(cols)
        for c in w[1]:
            c.fill, c.font = head_fill, head_font
            c.alignment = Alignment(vertical="center", wrap_text=True)
        for r in rows:
            w.append(r)
        w.freeze_panes = "A2"
        if rows:
            w.auto_filter.ref = w.dimensions
        for i, _ in enumerate(cols, 1):
            w.column_dimensions[get_column_letter(i)].width = (widths or {}).get(i, 16)
        return w

    rv = openpyxl.Workbook()
    summ = rv.active
    summ.title = "Summary"
    neg_spend = sum(n["spend"] for n in negations)
    neg_clicks = sum(n["clicks"] for n in negations)
    lines = [
        ("Run date", args.label),
        ("Bulk file", st.get("bulk_file", "")),
        ("Search term source", st.get("source", "")),
        ("", ""),
        ("Negations in upload file", len(negations)),
        ("  - campaign negative exact", sum(1 for n in negations if n["kind"] == "kw" and n["level"] == "campaign" and n["match"] == "exact")),
        ("  - campaign negative phrase", sum(1 for n in negations if n["kind"] == "kw" and n["level"] == "campaign" and n["match"] == "phrase")),
        ("  - ad group negative keywords", sum(1 for n in negations if n["kind"] == "kw" and n["level"] == "adgroup")),
        ("  - negative ASINs (ad group)", sum(1 for n in negations if n["kind"] == "asin")),
        ("Spend on negated terms in report period", round(neg_spend, 2)),
        ("Clicks on negated terms in report period", int(neg_clicks)),
        ("Watch list (not negated)", len(watch)),
        ("Blocked by safety checks", len(blocked)),
        ("Sponsored Brands - add manually", len(sb_manual)),
        ("", ""),
        ("How to upload", "Amazon Ads console > Bulk operations > Upload spreadsheet: "
                          + "; ".join(f"'{p.name}'" + (f" in account {a}" if multi and a else "")
                                      for p, a in zip(bulk_paths, accounts or [""]))
                          + ". Check the upload history for errors."),
        ("Note", "Spend figures are from the report period in the bulk file; they show what these "
                 "terms cost, not a guaranteed saving."),
    ]
    for k, v in lines:
        summ.append([k, v])
    summ.column_dimensions["A"].width = 42
    summ.column_dimensions["B"].width = 90
    for r in summ.iter_rows():
        r[0].font = Font(bold=True)
        r[1].alignment = Alignment(wrap_text=True, vertical="top")

    by_camp = defaultdict(lambda: [0, 0.0])
    for n in negations:
        by_camp[n["campaign_name"]][0] += 1
        by_camp[n["campaign_name"]][1] += n["spend"]
    sheet(rv, "By campaign", ["Campaign", "Negations", "Spend on negated terms"],
          [[k, v[0], round(v[1], 2)] for k, v in sorted(by_camp.items(), key=lambda kv: -kv[1][1])],
          {1: 60, 2: 12, 3: 22})

    def lvl(n):
        if n["kind"] == "asin":
            return "Ad group (ASIN)"
        return "Campaign" if n["level"] == "campaign" else "Ad group"

    sheet(rv, "Negations", ["Campaign", "Ad group", "Search term", "Negative added", "Match", "Level",
                            "Clicks", "Spend", "Orders", "Reason", "Note", "Account"],
          [[n["campaign_name"], n["ad_group_name"], n["term"], n["text"], n["match"], lvl(n),
            int(n["clicks"]), round(n["spend"], 2), int(n["orders"]), n["reason"], n["note"], n.get("account", "")]
           for n in sorted(negations, key=lambda n: -n["spend"])],
          {1: 40, 2: 28, 3: 36, 4: 30, 5: 9, 6: 16, 7: 8, 8: 10, 9: 8, 10: 60, 11: 40, 12: 22})
    sheet(rv, "Watch list", ["Ad type", "Campaign", "Ad group", "Search term", "Clicks", "Spend", "Orders", "Why watch"],
          [[w.get("ad_type", "SP"), w["campaign_name"], w.get("ad_group_name", ""), w["term"], int(w["clicks"]),
            round(w["spend"], 2), int(w["orders"]), w["reason"]] for w in sorted(watch, key=lambda w: -w["spend"])],
          {2: 40, 3: 28, 4: 36, 8: 60})
    sheet(rv, "Blocked", ["Campaign", "Ad group", "Search term", "Clicks", "Spend", "Orders", "Blocked because", "Original reason"],
          [[b["campaign_name"], b["ad_group_name"], b["term"], int(b["clicks"]), round(b["spend"], 2),
            int(b["orders"]), b["blocked_because"], b["reason"]] for b in blocked],
          {1: 40, 2: 28, 3: 36, 7: 55, 8: 50})
    sheet(rv, "SB - add manually", ["Campaign", "Search term", "Negate as", "Match", "Clicks", "Spend", "Reason"],
          [[s["campaign_name"], s["term"], s["negate_text"], s["match"], int(s["clicks"]), round(s["spend"], 2), s["reason"]]
           for s in sb_manual],
          {1: 40, 2: 36, 3: 30, 7: 60})
    rv.save(review_path)

    # ---------------- negation log rows + email summary ----------------
    today = date.today().isoformat()
    log_rows = []
    for n in negations:
        log_rows.append([today, str(n["campaign_id"]), str(n["ad_group_id"]) if (n["kind"] == "asin" or n["level"] == "adgroup") else "",
                         f'asin="{n["text"]}"' if n["kind"] == "asin" else n["text"],
                         "ASIN" if n["kind"] == "asin" else n["match"],
                         "adgroup" if (n["kind"] == "asin" or n["level"] == "adgroup") else "campaign",
                         n["campaign_name"], n["ad_group_name"], n["term"], int(n["clicks"]),
                         round(n["spend"], 2), n["reason"], args.report_id])
    (out_dir / "log_rows.json").write_text(json.dumps(log_rows, indent=0, ensure_ascii=False))

    top = sorted(negations, key=lambda n: -n["spend"])[:10]
    lines_txt = [f"Search term negation run {args.label}", "",
                 f"Negatives ready to upload: {len(negations)}",
                 f"These terms cost {neg_spend:.2f} in the report period (what they cost, not a guaranteed saving).",
                 f"Watch list: {len(watch)}   Blocked by safety checks: {len(blocked)}   "
                 f"Sponsored Brands to add by hand: {len(sb_manual)}", ""]
    if top:
        lines_txt.append("Highest-spend negatives:")
        for n in top:
            lines_txt.append(f"- {n['term']} -> {n['match']} {lvl(n).lower()} in {n['campaign_name']} "
                             f"({n['spend']:.2f}): {n['reason']}")
        lines_txt.append("")
    upl = "; ".join(f"'{p.name}'" + (f" (upload in the {a} account)" if multi and a else "")
                    for p, a in zip(bulk_paths, accounts or [""]))
    lines_txt += [f"To apply: Amazon Ads > Bulk operations > Upload spreadsheet > {upl}. Skim the attached review "
                  "file first.",
                  "To keep a term, add it to the Rules tab of the account sheet as 'Never negate'."]
    (out_dir / "email_summary.txt").write_text("\n".join(lines_txt))

    # ---------------- self-check on the upload file ----------------
    problems = []
    seen = set()
    for bp in bulk_paths:
      chk = openpyxl.load_workbook(bp, read_only=True)
      cws = chk.worksheets[0]
      for i, r in enumerate(cws.iter_rows(min_row=2, values_only=True), start=2):
          ent = (r[need["entity"]] or "").lower()
          cidv = r[need["campaign_id"]]
          if not (isinstance(cidv, str) and cidv.isdigit()):
              problems.append(f"row {i}: Campaign ID '{cidv}' is not a numeric ID")
          if ent in ("negative keyword", "negative product targeting"):
              agv = r[need["ad_group_id"]]
              if not (isinstance(agv, str) and agv.isdigit()):
                  problems.append(f"row {i}: Ad Group ID '{agv}' is not a numeric ID")
          if "keyword" in ent:
              kt = r[need["keyword_text"]] or ""
              mt = (r[need["match_type"]] or "").lower()
              if not kt:
                  problems.append(f"row {i}: empty Keyword Text")
              if "phrase" in mt and len(kt.split()) > 4:
                  problems.append(f"row {i}: negative phrase over 4 words")
              if len(kt.split()) > 10 or len(kt) > 80:
                  problems.append(f"row {i}: keyword too long")
          k = tuple(str(x) for x in r)
          if k in seen:
              problems.append(f"row {i}: duplicate row")
          seen.add(k)
      chk.close()

    def ref(p):
        p = Path(p).resolve()
        return f"sha256:{hashlib.sha256(p.read_bytes()).hexdigest()}:{p.as_posix()}"

    result = {
        "bulk_upload_files": [str(p) for p in bulk_paths],
        "accounts": accounts,
        "review_file": str(review_path),
        "attachment_refs": {**{p.name: ref(p) for p in bulk_paths}, review_path.name: ref(review_path)},
        "log_rows_file": str(out_dir / "log_rows.json"),
        "email_summary_file": str(out_dir / "email_summary.txt"),
        "upload_header_from": st.get("header_source", ""),
        "negations": len(negations),
        "spend_on_negated_terms": round(neg_spend, 2),
        "watch": len(watch),
        "blocked": len(blocked),
        "sb_manual": len(sb_manual),
        "unknown_ids": unknown,
        "protected_terms_loaded": protected,
        "self_check_problems": problems,
    }
    print(json.dumps(result, indent=1))
    if problems:
        sys.exit("Self-check found problems - fix before uploading.")


if __name__ == "__main__":
    main()
