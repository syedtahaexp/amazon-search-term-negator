---
name: amazon-search-term-negator
description: Automates Amazon Ads search term negation. Sets up a daily search term report by email and a Google account sheet, then on a schedule reads the report from Gmail, finds irrelevant search terms and emails a ready-to-upload bulk file of negatives. Also works one-off from an attached bulk file. Use for search term negation, negative keywords, wasted ad spend or search term report reviews on Amazon.
---

# Amazon Search Term Negator

Finds search terms that don't fit the advertised product and prepares the negatives as an
Amazon bulk upload file. Scripts handle data, IDs and safety checks; you judge relevance.
Nothing is ever uploaded to Amazon by you: the user uploads the file (one click in Bulk operations).

`SKILL_DIR` below means this skill's folder. Work inside the working directory (`pwd`), never
/tmp: Gmail and Drive can only attach files from the working directory. Install openpyxl if
missing (`pip install openpyxl`, add `--break-system-packages` if pip asks).

## Pick the mode

| The user... | Mode | Read |
|---|---|---|
| wants it automated, "set it up", or has no account sheet yet | **Setup** | `references/setup.md` |
| is a scheduled task, or says "run it" and an account sheet exists | **Run** | `references/run.md` |
| attaches a bulk file or a report and wants negatives now | **Manual** | below |
| wants to see how it works | **Demo**: Manual mode on `assets/example/` (fictional), say it is a demo | below |

If unclear, ask one question: automate it (Setup) or a one-off from a file (Manual)?

**Setup** creates, per Amazon account: a daily search term report emailed to the user (the
user clicks through Amazon's Reporting page with your steps), an account sheet in their Google
Drive (Settings, Naming convention, Products, Rules, Negation log), a first run, and a scheduled
task every 2-3 days. Needs the Gmail, Google Sheets and Google Drive connectors.

**Run** reads the sheet, downloads the newest report from the email link, reviews, builds, emails
the upload file + review report, and logs the negatives in the sheet so they are not suggested
again.

## Manual mode

Inputs: a bulk file (.xlsx, downloaded with "Sponsored Products search term data" ticked) or a
unified Reporting search term report that has Campaign ID and Ad group ID columns. For product
context use the account sheet if one exists (read it as in run.md step 1), else the profile
template `assets/account_profile_template.md` (offer to fill it with them). Download steps and
upload help: `references/bulk_format.md`.

```
python SKILL_DIR/scripts/prepare.py --bulk <bulk.xlsx> [--sheet run/sheet] --out run
python SKILL_DIR/scripts/prepare.py --report <report.csv> [--sheet run/sheet] --out run
```
Then review the packs and build exactly as in run.md steps 4-5 (add `--profile <profile.md>` to
build_bulk.py when using a profile). Send both files with SendUserFile and summarise.

## Reviewing (all modes)

Read `references/relevance_rules.md` before the first pack. Judge each term against the product
advertised in its own campaign/ad group; when unsure, do not negate. Decisions file:
`id,decision,match,level,negate_text,reason`, NEGATE and WATCH rows only. If prepare reports more
than about 1,500 terms, use `--max-terms` (the sheet's "Max terms per run" does this in Run mode);
packs are ordered by spend, so the biggest waste is reviewed first.

## What to tell the user after a run

Number of negatives; the spend those terms had in the report period (what they cost, not a
guaranteed saving); 3-5 example negatives with reasons; anything that needs them (watch list,
blocked items, Sponsored Brands terms to add by hand, campaigns with no product match, report
warnings). Remind them to skim the review file before uploading, to keep a term by adding it to
Rules as "Never negate", and that if they edit the upload file they should only delete whole rows.

## Rules that do not bend

- Never upload to Amazon, never invent or edit IDs: every ID comes from the report or bulk file.
- Never negate brand/protected terms or terms with orders (unless the user explicitly asks;
  build_bulk.py `--allow-converting`).
- Relevance first: "relevant but not converting yet" is WATCH with a bid note, not a negative.
- Sponsored Products negatives go in the upload file; Sponsored Brands are listed for manual entry.
- Only append to the Negation log after the results email went out, so failed runs are retried.
- The emailed report link opens for anyone who has it: never forward it or put it in shared places.
