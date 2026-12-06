# Setup and usage guide

## 1. Install the skill

See [Install](../README.md#install) in the README. Test it with
`Run the search term negator demo` in a new chat.

## 2. Set up an account (one time, about 20 minutes)

Start a new chat and type **Set up the search term negator for (account name)**. Claude walks
you through:

1. **Connectors**: checks that Gmail, Google Sheets and Google Drive are connected.
2. **Amazon report**: you create a daily scheduled search term report in Amazon (settings below).
   Claude downloads one from your email to check the columns.
3. **Account sheet**: Claude creates it in your Google Drive and sends you the link.
4. **Naming convention**: Claude reads your campaign names, explains the pattern back to you, and
   records it once you confirm. ASINs inside campaign names are matched automatically.
5. **Products**: you send product links; Claude reads each product page and fills in what the
   product is and is NOT. Check the "It is NOT" column; it drives most decisions.
6. **Rules**: brand names to never negate, competitor brands and policy, always-irrelevant themes.
7. **Upload template** (recommended): download one bulk file once so upload files match your
   account's template exactly.
8. **First run and schedule**: Claude runs it once with you, then sets up a scheduled task every
   2 or 3 days at a time you choose.

One sheet and one scheduled task per Amazon account.

## 3. Amazon report settings

Create the report on Amazon's Reporting page: **Measurement & Reporting > Reporting > Create
report**. (The old "Sponsored ads reports" page closes on 31 December 2026 and its schedules are
deleted.) Labels may differ slightly in your console.

| Setting | Choose |
| --- | --- |
| Report name | e.g. `Search Term Report - Negator` |
| Ad product filter | Sponsored Products |
| Dimensions | Campaign (ID and name), Ad group (ID and name), Search term, Targeting, Targeting match type, plus a time dimension |
| Metrics | Impressions, Clicks, Total cost, Purchases, Sales |
| Report period | Last 30 days (14 for very large accounts) |
| Delivery | Daily, a few hours before the scheduled run |
| Send to | Only your own email address |

## 4. The account sheet

| Tab | What it holds |
| --- | --- |
| Settings | Report name, who gets results, default level, minimum clicks, max terms per run, competitor policy |
| Naming convention | Delimiter, which part of a campaign name holds the product code, what your codes mean |
| Products | One row per product: what it is, attributes, who it is for, what it is NOT |
| Rules | Never negate, Always irrelevant, Competitor brand |
| Negation log | Every negative prepared, with IDs, reason and date |
| Recent negations | Last 45 days of the log (formula), so a term is not suggested twice |

Do not rename tabs or header rows. To stop a term being negated again, add it to Rules as
**Never negate**.

## 5. Each run

1. Reads the account sheet.
2. Finds the newest Amazon "Your report is ready" email and downloads the report (stops if it is
   the same report as last time).
3. Matches each campaign to its product through the naming convention.
4. Judges the highest-spend search terms with no orders against the advertised product.
5. Builds the upload file(s) and review report and runs the safety checks.
6. Emails you the files and logs the negatives.

If something fails (no report email, expired link, missing columns) you get a short email saying
what to check.

## 6. Review and upload

1. Open **Negations Review** and scan the **Negations** sheet (highest spend first).
2. Disagree with a row? Delete that whole row in the upload file (leave ID cells untouched) and
   add the term to Rules as Never negate.
3. Amazon Ads > **Bulk operations > Upload spreadsheet**. Upload each file in its own advertiser
   account.
4. Check the upload history for errors.
5. Add the **SB - add manually** terms in the console; glance at the **Watch list** for bid ideas.

## 7. One-off runs from a bulk file

Amazon Ads > **Bulk operations > Create spreadsheet for download**: last 30 days, tick
**Sponsored Products data** and **Sponsored Products search term data**, leave **Exclude items
with zero impressions** unticked. Attach the file in a chat and type
**Run the search term negator on this bulk file**.

## 8. Troubleshooting

| Problem | Fix |
| --- | --- |
| No new report email in the last 3 days | Check the report schedule and Send to address in Amazon Ads > Reporting |
| Report link expired | Links last 48 hours; schedule runs within a day of the report delivery |
| Columns missing | Add Campaign ID, Ad group ID, Search term, Clicks, Total cost and Purchases to the report |
| Campaigns with "no product match" | Add the product to the Products tab or fix the naming convention |
| Scheduled runs wait for approval | Switch the scheduled task to automatic approval in its settings, if your organization allows it |
| Upload error: invalid entity or product | Console language was not English when the template was captured; capture it again |
| Upload error: duplicate negative | The negative already exists (added by hand); that row is harmless |
| Your email scanner hides the report link | Send the report to an inbox without link rewriting, or use one-off runs |
