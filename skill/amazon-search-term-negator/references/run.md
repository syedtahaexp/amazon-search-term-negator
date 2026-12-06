# Automated run (email report + account sheet)

Works the same in a scheduled task and in a chat. Use a fresh folder inside the working
directory, e.g. `run_<date>/` (never /tmp: attachments can only be sent from the working
directory). If any step fails, jump to "When something fails".

## 1. Read the account sheet

Spreadsheet ID comes from the task prompt or the user (it is the long ID in the sheet URL).
With Google Sheets `get_values`, read these ranges and save each result's JSON as-is
(`{"values": [...]}`) to `run/sheet/<name>.json`:

| Range | File |
|---|---|
| `Settings!A1:C40` | settings.json |
| `'Naming convention'!A1:C20` | naming.json |
| `Products!A1:J500` | products.json |
| `Rules!A1:C1000` | rules.json |
| `'Recent negations'!A1:F5000` | recent_negations.json |

Note from Settings: Amazon report name, Report sender, Send results to, Max terms per run,
Email when nothing to negate, Last processed report ID, and the row numbers of
"Last processed report ID" and "Last run" (for step 7).

## 2. Get the newest report

Gmail `search_threads` with
`from:<Report sender> subject:"Your report is ready" "<Amazon report name>" newer_than:3d`
and take the newest message (use `get_thread` if needed to find it). `get_message` with
`messageFormat: FULL_CONTENT`. In `htmlBody`, find the **Download report** link: prefer the URL in
an `originalsrc` attribute or after `title="Protected by Avanan: `; otherwise the `href`. Copy it
exactly (signature included). Then:
```
python SKILL_DIR/scripts/fetch_report.py --url "<link>" --out run/report.csv
```
- Exit 2 (HTTP 403/expired): try the same link from the other attribute once; if it still fails,
  stop and report "report link expired or unreadable".
- `report_id` equal to Settings "Last processed report ID": stop; nothing new (no email unless
  this was a chat request).
- `missing_required` not empty: stop and tell the user which columns to add to the report.

## 3. Prepare

```
python SKILL_DIR/scripts/prepare.py --report run/report.csv --sheet run/sheet --out run \
  --max-terms <Max terms per run, default 1000>
```
Read the printed summary. Note `warnings` and `campaigns_in_review_without_product_match`
(campaigns whose product is unknown: mention them in the email so the user can add products
or fix the naming convention).

## 4. Review

Read `references/relevance_rules.md` once, then every `run/review_pack_NN.md` in order. Each pack
starts with the account rules and the products it covers. Write `run/decisions.csv`
(`id,decision,match,level,negate_text,reason`, NEGATE and WATCH rows only). Do the self-check at
the end of the rules file.

## 5. Build

```
python SKILL_DIR/scripts/build_bulk.py --run run --decisions run/decisions.csv \
  --out-dir run/out --report-id <report_id>
```
If `self_check_problems` is not empty, fix and rebuild. Never send a file that failed.

## 6. Send the results

If `negations` is 0 and Settings says not to email when there is nothing to negate, skip the
email. Otherwise Gmail `send_message` to "Send results to":
- subject: `Search term negatives ready - <account> - <date> (<n> negatives)`
- body: the text of `run/out/email_summary.txt`, plus one line on any warnings or unmatched
  campaigns from step 3
- attachments: every file in `attachment_refs` printed by build_bulk.py (one upload file per
  advertiser account when the report covers several accounts, plus the review file), `content` =
  the `attachment_refs` value,
  `filename` = the file names, `mimeType` =
  `application/vnd.openxmlformats-officedocument.spreadsheetml.sheet`. Leave out the upload file
  when it has 0 negatives.
In a chat, also send both files with SendUserFile.

## 7. Update the sheet

- Append `run/out/log_rows.json` to the Negation log: Sheets `append_values`,
  range `'Negation log'!A1`, values = the rows exactly as in the file (IDs stay strings).
- Write the report ID and today's date to Settings column B on the "Last processed report ID"
  and "Last run" rows (`update_values`).
Do these only after the email went out (or was deliberately skipped), so a failed run is retried
next time.

## When something fails

Send a short email to "Send results to" (or say in chat): what failed, at which step, and what the
user can do (e.g. "no report email in the last 3 days: check the schedule in Amazon Ads >
Reporting"). Do not write to the Negation log on a failed run.
