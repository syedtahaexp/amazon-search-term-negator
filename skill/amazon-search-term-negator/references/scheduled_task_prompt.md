# Scheduled task prompt

Fill in the brackets and use this as the scheduled task's prompt. Each run starts fresh with no
memory of the setup chat, so the prompt must carry everything.

```
Use the amazon-search-term-negator skill in automated run mode (references/run.md) for this account:

- Account: [account name]
- Account sheet: [Google Sheet URL]  (spreadsheet ID: [ID])
- Send results to: [email]

Read the account sheet, fetch the newest Amazon "Your report is ready" email for the report named
in Settings, review the search terms, build the bulk upload file and review report, email both
to the address above, then append the new negatives to the Negation log and update
"Last processed report ID" and "Last run" in Settings. If there is no new report, stop without
emailing. If something fails, email a short note saying what failed and what to check.
Never upload anything to Amazon.
```

Suggested schedule: every 2 or 3 days, a few hours after the Amazon report's daily delivery
time, in the user's time zone. Not a computer task: it needs no local device.
