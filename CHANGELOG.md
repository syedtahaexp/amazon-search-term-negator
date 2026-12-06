# Changelog

## 1.0.0 - 2026-12-06

First public release.

- Automated mode: reads Amazon's scheduled search term report from Gmail (unwraps Amazon and
  email-security links), uses campaign and ad group IDs straight from the report, no bulk file needed.
- Guided setup: Amazon report settings, account sheet in Google Drive (settings, naming convention,
  products, rules, negation log), first run, scheduled task.
- Campaign-to-product matching from the naming convention: ASINs in campaign names, product-code
  position and match tokens.
- Bulk upload file builder for Sponsored Products: campaign / ad group negative exact and phrase
  keywords and negative ASINs; one file per advertiser account.
- Review report: negatives with reasons and spend, watch list, blocked items, Sponsored Brands
  terms for manual entry.
- Safety checks: brand / protected terms (including phrase roots that would block brand searches),
  converting terms, own ASINs, competitor ASIN click threshold, own keywords, phrase-root clashes,
  Amazon word / character limits, recent negations, file self-check.
- One-off mode from an attached bulk file or report, and a fictional demo account.
