# Relevance rules: how to judge a search term

Read this before the first review pack of a session. The job is **relevance**: would a shopper
who typed this term plausibly want the product advertised in this ad group? Performance
(clicks without sales) is a bid problem, not a negation reason, except for ASIN terms (see below).

The core asymmetry: a wrong negative silently blocks sales for months; a missed irrelevant term
costs a few more clicks until the next run. **When unsure, do not negate.**

## The three decisions

**NEGATE**: the term clearly asks for something the advertised product is not. Typical cases:
- A different product type: an accessory, part or companion item when you sell the main item
  ("bottle cleaning brush", "replacement lid") or the main item when you sell the accessory.
- The wrong user when the product is built for one: pets vs people, baby vs adult, a specific
  gender only when the product is clearly gendered.
- A hard spec mismatch: incompatible device or model ("for iphone 12" on an iPhone 15 case), a
  material the shopper explicitly wants and you do not offer ("glass" on a steel bottle), a size
  or count that no variation of the listing covers.
- Non-buying intent: how to, diy, repair, manual, jobs, free, used, rental, meaning, review video.
- Clearly different categories that slipped in through broad or auto matching ("insulated lunch
  bag" on a water bottle).
- Anything on the account's "Always irrelevant" list.

**WATCH**: related but uncertain. Goes in the review report, not the upload file:
- Adjacent sizes, counts or variants ("64 oz" when you sell 32 oz).
- Competitor brand terms for the same product type, unless the account settings say to negate
  them. They often convert (shoppers compare brands); check the pack's converting terms before
  going against them.
- Generic, high-level terms ("water bottle") that are relevant but broad.
- Relevant terms with clicks and no sales yet (suggest a bid review in the reason).
- Irrelevant-looking terms that already have orders (the script blocks these anyway).

**KEEP**: relevant terms. Leave them out of the decisions file.
- Plurals, misspellings, word-order changes and other languages of relevant terms.
- Your own brand and anything on the account's "Never negate" list.
- Terms describing a feature you actually have, even if phrased oddly.

## Judge per campaign / ad group

A term is judged against the products advertised in **its** campaign or ad group (the
"Advertises" line in the pack; the pack's "Products in this pack" section, or the account
profile, says what each product is and is NOT). "kids water bottle" is irrelevant in the adult
bottle campaign and the best term in the kids campaign. If the product is UNKNOWN or has no
details, use the campaign name, ad group name and targets as context, and mark borderline terms
WATCH instead of NEGATE.

Read the naming convention notes in the pack header. They tell you a campaign's intent: in a
competitor conquest campaign, competitor brand terms and competitor ASINs are the point, so do
not negate them for being competitors; negate them only if they are for a different product
type. In auto and category campaigns, broader matching is expected, so judge only relevance.

## ASIN search terms (b0xxxxxxxx)

ASINs marked **OWN** in the pack are the account's own products: never negate them (whether to
stop one product's ads showing on another is a strategy call, not relevance; the script blocks
it anyway). The rest come from auto and product-targeting campaigns, and you usually cannot see
the product.
Negate an ASIN only when it has **zero orders and clicks at or above the account's ASIN
threshold** (Settings "Competitor ASIN clicks threshold"; default 10 clicks), or when the user
named it. Otherwise WATCH if it has notable spend, or leave it.

## Match type

- **exact (default)**: blocks this term (and its close variants such as plurals) only.
- **phrase**: blocks every search containing the root. Use only when a short root (1 to 3 words)
  is irrelevant in *any* search for this campaign's products: "dog", "lunch bag", "replacement
  lid". Put the root in `negate_text`. Never use a phrase root made of generic words (product
  nouns like bottle or case, sizes, colours, "for", "with", "best", "cheap") or a word that appears
  in your own targeted keywords. The script switches phrase to exact if the root would also block a
  targeted keyword or a converting term, but do not rely on that: choose carefully.
- The review pack's "Recurring words" line lists roots that show up across several wasted terms
  and never in a converting term. They are hints, not instructions.

Amazon limits: negative exact up to 10 words, negative phrase up to 4 words, 80 characters each.

## Level

- **campaign (default)**: the term is wrong for every ad group in the campaign. Usual case.
- **adgroup**: the campaign has several ad groups advertising different products and the term is
  wrong for only one of them. ASIN negatives are always ad group level (the script handles it).

## Writing the decisions file

CSV with a header row. Only NEGATE and WATCH rows. Keep reasons short, specific and readable
by a client: say what the shopper wants and why it does not fit.

```
id,decision,match,level,negate_text,reason
T00007,NEGATE,phrase,campaign,cleaning brush,Accessory search; we sell bottles not brushes
T00012,NEGATE,exact,adgroup,,Kids intent; this ad group advertises the adult 32 oz bottle
T00010,WATCH,,,,64 oz is larger than our 32 oz; same category, check performance
T00009,NEGATE,,,,Competitor ASIN: 14 clicks, no orders
S00001,NEGATE,exact,,,Baby feeding bottle; different product
```

Quote a reason with double quotes if it contains a comma.

## Final self-check before building

Re-read the NEGATE rows once, highest spend first. For each, ask: could a real shopper for this
product have typed this? If yes, change it to WATCH or delete the row. Look especially at short
generic terms, size and colour words, and anything you negated with phrase match.
