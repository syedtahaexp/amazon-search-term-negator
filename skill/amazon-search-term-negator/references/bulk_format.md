# Amazon bulk files: download, output format and upload

## Downloading the right bulk file (tell the user exactly this)

1. Amazon Ads console (advertising.amazon.com), with the console language set to **English**.
2. Left menu: **Bulk operations** > **Create spreadsheet for download** (custom spreadsheet).
3. Date range: **last 30 days** (use 60 for small accounts; Amazon keeps about 65 days of
   search term data and caps a custom download at 60 days).
4. Tick **Sponsored Products data** and **Sponsored Products search term data**.
   Optional: **Sponsored Brands data** and **Sponsored Brands search term data**.
5. Leave **"Exclude items with zero impressions" unticked**. Existing negatives have no
   impressions; if they are excluded the tool cannot tell what is already negated.
6. Ticking "Exclude terminated campaigns" is fine and makes the file smaller.
7. Create, wait for it to generate, download the .xlsx and attach it as is.

The file contains a **Sponsored Products Campaigns** sheet (campaigns, ad groups, product ads,
keywords, existing negatives, with real numeric IDs) and an **SP Search Term Report** sheet.

Alternative input: a search term report from Amazon's unified Reporting page (Measurement &
Reporting > Reporting) that includes Campaign ID and Ad group ID columns, passed with `--report`.
No bulk file is needed then. An older report with names only can be combined with a bulk file
(`--bulk file.xlsx --str report.csv`) to look up the IDs.

## What the upload file contains

One sheet named like the source sheet ("Sponsored Products Campaigns") with the exact header row
copied from the user's own download, so column names and order always match their account.
Rows use Operation = Create and State = enabled:

| Negative | Entity | IDs filled | Other fields |
|---|---|---|---|
| Campaign negative exact / phrase | Campaign Negative Keyword | Campaign ID | Keyword Text, Match Type = negativeExact / negativePhrase |
| Ad group negative exact / phrase | Negative Keyword | Campaign ID, Ad Group ID | Keyword Text, Match Type |
| Negative ASIN | Negative Product Targeting | Campaign ID, Ad Group ID | Product Targeting Expression = asin="B0XXXXXXXX" |

Entity, match type and state spellings are copied from the user's own file when present.
IDs are written as text so Excel cannot round them. Campaign and ad group names go only in the
"(Informational only)" columns, which Amazon ignores, so a person can read the file.

Sponsored Brands negatives are not written to the upload file; they are listed in the review
report ("SB - add manually") to add in the console.

## Uploading

Amazon Ads console > Bulk operations > **Upload spreadsheet** > choose the "Negations Bulk
Upload" file. Then open the upload history and check the processing report for errors.
Changes can take a few days to show in reports.

## Common upload errors

| Error | Usual cause | Fix |
|---|---|---|
| Invalid entity / product / operation | Console language not English, or a value edited by hand | Re-download in English and rerun |
| Invalid Campaign ID / Ad Group ID | ID changed by Excel (scientific notation) or campaign archived | Do not open and resave the file in Excel before upload; rerun with a fresh bulk file |
| Duplicate negative keyword | Negative was added since the bulk file was downloaded | Harmless for that row; use a fresh bulk file next time |
| Keyword too long | Over 10 words (exact) or 4 words (phrase) | The tool blocks these; check if the file was edited |
| Not processed | Another row in the file failed first | Fix the root error and re-upload only the failed rows |
| System error / server busy | Amazon-side | Upload again later |
