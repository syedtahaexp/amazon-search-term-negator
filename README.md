# Amazon Search Term Negator

A Claude skill that finds irrelevant Amazon Ads search terms and prepares the negatives as a
ready-to-upload bulk file. Set it up once and it runs on a schedule: Claude reads the search
term report Amazon emails you, judges every term against the product each campaign advertises,
and emails you the upload file. The only manual step is uploading it in Amazon Ads.

No Amazon Ads API, no third-party tool: it runs inside your own Claude account with your own
Gmail and Google Sheets.

Created by Syed Taha Ali.

## What you get each run

- **Negations Bulk Upload (date).xlsx**: Sponsored Products campaign and ad group negative
  exact / phrase keywords and negative ASINs, with real campaign and ad group IDs. One file per
  advertiser account when your report covers several accounts.
- **Negations Review (date).xlsx**: every negative with its reason and spend, plus a watch list,
  anything the safety checks blocked, and Sponsored Brands terms to add by hand.

## How it works

1. Amazon emails you a daily search term report (you schedule it once in Amazon Ads > Reporting).
2. On a schedule (e.g. every 2-3 days) Claude finds the newest report email and downloads it.
3. It reads your account sheet in Google Drive: naming convention, products, rules, negation log.
4. It matches each campaign to its product, judges the highest-spend non-converting terms, and
   builds the upload file. Scripts handle the IDs, file format and safety checks.
5. It emails you both files and logs the negatives so nothing is suggested twice.

## Built-in safety checks

| Check | What it prevents |
| --- | --- |
| Never-negate list | Blocking your brand or protected terms (also stops phrase negatives that would block brand searches) |
| Converting terms | Negating a term that already has orders |
| Your own ASINs | Negating your own products when they appear as search terms |
| Competitor ASIN threshold | Negating a competitor ASIN before it has N clicks with no orders |
| Your own keywords | Negating a keyword you target (needs Targeting in the report) |
| Phrase root clash | A phrase negative that would also block a converting term; switched to exact |
| Amazon limits | Negatives over 10 words (exact), 4 words (phrase) or 80 characters |
| Negation log | Suggesting a term again that was negated in the last 45 days |
| File self-check | Non-numeric IDs, empty keywords, duplicate rows |

When unsure, Claude leaves a term alone: a wrong negative can block sales for months, a missed
one costs a few clicks until the next run.

## Requirements

- Claude with **Skills** and **code execution** enabled (and **scheduled tasks** for automation).
  On Team and Enterprise plans an admin may need to allow them.
- **Gmail**, **Google Sheets** and **Google Drive** connected in Claude (automated mode).
- Amazon Ads console access, console language set to **English**.

Outlook / Excel users can still use the one-off mode with a bulk file.

## Install

**Claude app (web / desktop)**

1. Download `amazon-search-term-negator.skill` from the latest
   [Release](../../releases/latest).
2. Upload it in the Skills area of your Claude settings, or open the file in a chat and save it
   as a skill if that option is shown.

**Claude Code**

```bash
unzip amazon-search-term-negator.skill -d ~/.claude/skills/
# or from a clone of this repo:
cp -r skill/amazon-search-term-negator ~/.claude/skills/
```

## Quick start

| Type this in Claude | What happens |
| --- | --- |
| `Run the search term negator demo` | Full run on a fictional account, so you can see the output |
| `Set up the search term negator for <account>` | Guided setup: Amazon report, account sheet, naming convention, products, rules, first run, schedule |
| `Run the search term negator on this bulk file` (with a bulk file attached) | One-off run, results in the chat |

Full guide: [docs/SETUP.md](docs/SETUP.md)

## Repository layout

```
skill/amazon-search-term-negator/   the skill itself
  SKILL.md                          instructions Claude follows
  scripts/                          report download, data prep, bulk file builder, sheet template
  references/                       setup steps, automated run, relevance rules, bulk file format
  assets/                           profile template and a fictional demo account
docs/SETUP.md                       setup and usage guide for users
tools/build_skill.sh                packages the skill into dist/amazon-search-term-negator.skill
.github/workflows/release.yml       builds the .skill and attaches it when a version tag is pushed
```

## Build the .skill file from source

```bash
./tools/build_skill.sh
# -> dist/amazon-search-term-negator.skill
```

A `.skill` file is a zip of the `amazon-search-term-negator` folder (with `SKILL.md` inside it).

## Privacy and security

- Everything runs in your own Claude account; reports, sheets and results stay in your Gmail,
  Google Drive and Claude workspace.
- Amazon's report email contains a download link that anyone holding it can open for 48 hours.
  Send reports only to your own inbox and never forward them.
- The skill never uploads to Amazon and never changes campaigns. You review and upload.

## Limitations

- Sponsored Brands negatives are listed for manual entry (their bulk format differs by campaign
  version); Sponsored Display has no search terms.
- Very large accounts are reviewed in order of spend, up to a set number of terms per run.
- Built for Gmail and Google Sheets.

## License

[MIT](LICENSE)
