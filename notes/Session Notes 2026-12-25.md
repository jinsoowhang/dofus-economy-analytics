# Session Notes — 2026-12-25

## Tal Kasha listing evidence

- The owner approved [Muse's revised first slice](https://duchessnikki.slack.com/archives/C0BTHDRR013/p1798233208105489) after reviewing the profitability snapshot.
- Bulk listing retains the existing paste format and accepts optional lowest
  competing ask, roll label, and observed timestamp. Repricing accepts market
  context through Sales Activity, Price Review, and the scoped automation API.
  Comparable asks are private, append-only equipment observations. A backdated
  observation stays in history, and a change of roll label never silently
  reuses another label's ask.
- New Tal Kasha listings freeze the verified ingredient lines, prices, sources,
  and confidence at creation. Equivalent units in a batch share the snapshot.
  Structured API callers may supply actual unit costs. Incomplete snapshots
  still produce unknown realized profit. Legacy sales and snapshots retain
  their earlier behavior and values.
- Listing events preserve the original listing date and record reprices,
  relists, sales, withdrawals, and bulk reversals. Bulk sales default to
  approximate time windows. Listing reads expose forward profit at the
  comparable ask separately from realized profit and the existing own-price
  estimate.
- The analytics views and ingredient queue changes follow once evidence has
  accumulated. The version 1 workspace ZIP keeps its existing contents.
  Full SQLite backups cover the new records.

## Verification and deployment

- The full check passed with 548 Python tests, nine dbt seeds, all 126
  dbt build and test nodes, SQL lint, and the public-file check.
- Deployed migration 0018 after integrity-checked backups of both hosted
  SQLite databases. The recipe gate matched all 4,526 pinned Tal Kasha recipes.
  The deployed image passed isolated synthetic listing, comparable ask, cost
  snapshot, reprice, and sale checks. Compared both hosted databases with
  their backups and verified that prior listings, prices, and plans were
  preserved exactly.
- Verified the HTTPS home page, sign-in redirect for Sales Operations, and
  missing-token rejection for the new listing events endpoint. Private
  verification logs live under the ignored listing-evidence report folder.

## Overall craftable confidence

- Implemented the [approved Tal Kasha confidence add-ons](https://duchessnikki.slack.com/archives/C0BTHDRR013).
  The score gives equipment confidence half the weight and ingredient
  confidence the other half, with each ingredient weighted by its quantity
  times unit cost. It uses the existing confidence and age calculations and
  caps missing-price scores at 40. Eligible online fallback evidence is
  used only for research confidence.
- The automation API returns the same score on recipes, restock, and
  rankings, with individual components, missing/stale/weakest inputs, and
  a projected recheck gain. Rechecks model a fresh manual score of 95,
  holding known prices constant. An unpriced ingredient's gain is unknown
  until its cost share can be computed.
- Gold, Silver, Bronze, and Grey badges show whole scores on the recipe
  catalog, daily crafts, profit opportunities, Best Sellers, and restock
  pages. Hover or open the badge for the underlying evidence. Blair's pages
  use their existing views without the Tal Kasha badges.

### Confidence verification and deployment

- Checked the weighted formula, source aging, missing caps, recheck points,
  API agreement, and Blair isolation. Browser checks exercised the badge
  tooltip and keyboard control at mobile width in both themes.
- Took integrity-checked operator backups of both databases before updating
  the app. A read-only pinned audit matched all 4,526 recipes and the deployed
  image scored all 4,526 via a read-only SQLite connection. Existing listings,
  prices, plans, listing evidence, and recipes matched the backups exactly.
- Verified the public home page, the Recipes sign-in redirect, and Bearer
  authorization on the new Restock and Rankings API endpoints. Private logs
  are in the ignored craftable-confidence report folder.
- The full check passed with 553 Python tests, nine synthetic seeds, 126
  dbt build and test nodes, SQL lint, and the public-file check.

## Muse handoff workflow

- The owner requested a Slack update for Muse after every Dofus implementation
  or update. Added the delivery requirement to the repository instructions.
- Posted the listing evidence and craftable confidence release verification
  in [#dofus-touch](https://duchessnikki.slack.com/archives/C0BTHDRR013/p1798235277662809).

## Confidence medals and item detail

- Replaced the confidence pill with a tier-colored ribbon medal and a centered
  score. The medal retains the tooltip and keyboard-accessible breakdown.
- Scored Tal Kasha items now have the same medal beside the item title. The
  item page uses the shared score and refreshes the badge when price history
  is invalidated without a full page reload.
- Verified all four medal tiers and centered scores from 0 to 100 in both
  themes at mobile width, including keyboard disclosure. The item-page test
  checks score parity with the lists and the out-of-band update after an
  invalidation.
- Deployed after integrity-checked backups of both worlds. The read-only
  recipe audit matched all 4,526 pinned recipes. The deployed image rendered
  the shared medal for Moowolf Cloak and its public URL redirected to sign-in.
  Listings, prices, plans, listing evidence, and recipes matched the backups.
- The full check passed with 553 Python tests, nine synthetic seeds, 126
  dbt build and test nodes, SQL lint, and the public-file check.

## Remove the secondary relist form

- Removed the "Relist with a comparable ask" disclosure from Sales Activity
  and Price Review at the owner's request. Users continue to change the asking
  price through the existing editable price on either page. Bulk Sales and the
  scoped automation API still accept comparable quotes.
- A disposable Tal Kasha fixture verified both rendered pages and saved a
  normal price edit through each route. Both edits retained the original
  listing start time and recorded the new prices in listing history.
- Deployed after verified SQLite backups of both worlds. The pinned audit
  matched all 4,526 Tal Kasha recipes, prior operational records matched the
  backups, and the deployed templates retained standard price entry.
  Verified HTTPS sign-in redirects on both affected pages.
- The full check passed with 553 Python tests, nine synthetic seeds, 126
  dbt build and test nodes, SQL lint, and the public-file check.
