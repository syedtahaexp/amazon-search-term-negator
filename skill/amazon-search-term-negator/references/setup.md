# Setup: one-time onboarding for an account

Goal: by the end, the account has (1) a daily Amazon search term report arriving by email,
(2) an account sheet in Google Drive, (3) one successful run, (4) a scheduled task.
Do the steps in order, one message per step where the user must act. Tell them up front it takes
about 20 minutes. Everything lives in the working directory (`pwd`), never in /tmp: email
attachments can only be sent from the working directory.

## 0. Connectors

Needed: **Gmail** (read the report email, send results) and **Google Sheets** + **Google Drive**
(account sheet). Check your tool list; if one is missing, search the connector registry for it
and suggest it, and wait. Outlook/Excel users: say this version is built for Gmail and Google
Sheets; they can still use Manual mode.

## 1. The Amazon report (user does this; you check it)

First look for an existing one: search Gmail with
`from:no-reply@ads.amazon.com subject:"Your report is ready" newer_than:7d`.
If a search term report is there, skip to "Check it" below.

Otherwise give these steps (labels may differ slightly in their console):
1. Amazon Ads console > **Measurement & Reporting > Reporting** (the new unified Reporting page;
   the old "Sponsored ads reports" page closes on 31 Dec 2026 and its schedules are deleted).
2. **Create report** (or a search term template). Name it e.g. `Search Term Report - Negator`.
3. Filter **Ad product = Sponsored Products**.
4. Dimensions: **Campaign** (ID and name), **Ad group** (ID and name), **Search term**,
   **Targeting**, **Targeting match type**, plus a time dimension (a whole-period/summary option
   if offered, otherwise Date).
5. Metrics: **Impressions, Clicks, Total cost, Purchases, Sales**.
6. Report period: **last 30 days** (14 days for very large accounts).
7. **Delivery settings**: frequency **Daily**, a time a few hours before the scheduled run.
   **Send to**: only their own email address (anyone holding the link can open the report).
8. Submit. The first email can take until the next scheduled time.

**Check it** once an email exists: `get_message` with `messageFormat: FULL_CONTENT`, find the
"Download report" link (prefer the URL in an `originalsrc` or `title="Protected by ..."` attribute;
otherwise the `href`), then:
```
python SKILL_DIR/scripts/fetch_report.py --url "<link>" --out setup/report.csv
```
`missing_required` must be empty. If `missing_recommended` lists Targeting / Match type / Ad product,
ask them to add those (or the Ad product filter). A 403 means the link expired (48 hours): use a
newer email. If the report covers several advertiser accounts, that is fine: the build writes one
upload file per account (each must be uploaded in its own account).

If the user already keeps product notes or past keep/negate decisions somewhere (another sheet,
an earlier automation), read them first and reuse them: copy product details into the Products
tab, and set the competitor policy to match what they have actually been keeping. Ask before
assuming competitor terms should be negated; the default is to keep them.

## 2. Create the account sheet

```
python SKILL_DIR/scripts/make_sheet_template.py --account "<account>" --email "<their email>" \
  --report-name "<report name from the email subject>" --out "setup/Search Term Negator - <account>.xlsx"
```
Upload it with Google Drive `create_file`: `title` = "Search Term Negator - <account>",
`contentMimeType` = `application/vnd.openxmlformats-officedocument.spreadsheetml.sheet`,
`base64Content` = `sha256:<hash>:<absolute path>` (get the hash with `sha256sum`). Drive converts
it to a Google Sheet; keep the returned `id` (the spreadsheet ID) and link.
Then set the formula printed by the script into `'Recent negations'!A2` with Sheets
`update_formulas`. Give the user the link.

## 3. Naming convention

```
python SKILL_DIR/scripts/inspect_report.py --report setup/report.csv
```
Show the user 5 to 10 campaign names and your reading of the pattern (delimiter, which part holds
the product code, which parts mark ad type, what codes like CV/RK mean). Ask them to confirm or
correct, then write the `Naming convention` tab with `update_values` (rows 2-8, column B).
ASINs inside campaign names are matched automatically; the product-code position and the
Products tab's `Match tokens` cover names without ASINs. Ask what each strategy code means and
record it in Notes: e.g. a competitor conquest code tells the reviewer that competitor terms are
intended in those campaigns.

## 4. Products

Ask for their product list: product links or ASINs, with the product code used in campaign names.
(Offer: "send me the product links, I'll read the pages and fill the sheet.")
For each, fetch the product page (`https://www.amazon.<tld>/dp/<ASIN>`) with web fetch and write
one row: Product code, ASIN, Product name, Product URL, What it is, Key attributes (size,
material, count, compatibility), Who it is for, It is NOT. If Amazon blocks a page, ask for the
title and bullets instead. Write rows with `update_values` from `Products!A2`.
Then ask the user to read the **It is NOT** column and fix anything wrong; it drives most decisions.

## 5. Rules

Ask for: brand names and misspellings (Never negate), competitor brands (Competitor brand), and
themes that are never relevant (Always irrelevant). Write them to the `Rules` tab, one term per
row. Confirm the Settings values (default level, minimum clicks, competitor policy).

## 6. Upload template (recommended, once)

Ask for one bulk file (Bulk operations > custom spreadsheet, any short date range, Sponsored
Products data, English console). Run:
```
python SKILL_DIR/scripts/capture_header.py --bulk <file.xlsx>
```
and write the printed `bulk_file_header` into Settings > "Bulk file header". Without it the
default Amazon template header is used, which normally works; with it the upload file matches
their account exactly. This is the only time they need a bulk file.

## 7. First run

Run the automated workflow (`references/run.md`) now, while they watch. Send the results by email
and in the chat. Ask them to look at the review file and say if anything is off; fix the sheet
(Products "It is NOT", Rules) based on what they say.

## 8. Schedule it

Ask how often (every 2 or 3 days is typical) and what time; use their time zone. Create a
scheduled task with the session's scheduling tool (call it a "scheduled task" when talking to
them) using the prompt in `references/scheduled_task_prompt.md`, filled in. It runs in the cloud:
no computer needed. If the tool reports that runs will ask for approval, tell them runs would
stop and wait, and that they can switch the task to automatic approval in its settings if their
organization allows it. If no scheduling tool exists, say so and tell them to start a chat with
"Run the search term negator for <account>" every few days.

Finish with: the sheet link, when the first scheduled run is, what arrives by email, and the one
manual step (upload in Bulk operations).
