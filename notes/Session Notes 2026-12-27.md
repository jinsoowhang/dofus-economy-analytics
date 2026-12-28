# Session Notes 2026-12-27

## Tal Kasha bulk withdrawal

- Implemented the first item in Muse's December 26 automation backlog.
  `POST /listings/withdraw/bulk` previews withdrawals for the pasted item,
  quantity, and exact asking price. It matches active single-piece listings
  oldest first and reports mismatches and shortfalls per line.
- Confirmation consumes the scoped preview and records the withdrawal events,
  listing removals, and audit receipt together. Existing sold rows and other
  accounts stay outside the selection. Production verification uses synthetic
  listings on a temporary database.
- Verified on the VPS with synthetic preview, confirmation, mismatch reporting,
  and lifecycle history. The first deployment rolled back after the backup
  comparison saw a concurrent production sale. Confirmed the sold event and
  retried from fresh integrity-checked backups. Both databases passed the
  final checks, and the pinned recipe audit matched all 4,526 recipes.

## Automation search and read limits

- Added normalized literal name filters before pagination on recipes, prices,
  and listings. Recipes put exact matches first. The per-token rate limits
  are 240 reads and 60 writes per minute, counted separately.
- Ran the 12 automation tests and scoped Python lint and formatting checks.
  The full repository check ran for the preceding withdrawal change. Verified
  production reads and synthetic quota behavior on the deployed image, with
  integrity checks on both VPS databases and a clean pinned recipe audit.

## Restock queue

- The Tal Kasha API now lists sold-out craftables, matches the latest
  comparable ask to the last sold roll, and reports current cost, confidence,
  net, ROI, stress profit and capped restock quantity. The buy list combines
  ingredients for qualifying rows on the requested page in the existing
  market-list format.
- Verified the roll match, net calculation, cap and buy list in the automation
  suite. The hosted queue and market-list export responded in a read-only
  production check. Both VPS databases and the pinned recipe audit passed.

## Stale price alerts

- Added the Tal Kasha automation alert feed with independent ingredient and
  equipment thresholds. Ingredient alerts use eligible replacement-cost
  quotes. Equipment alerts use the latest comparable ask per roll and expose
  the craftable confidence and weakest inputs.
- All 14 automation tests passed. The deployed feed returned alerts on a
  read-only production check. Both databases and the pinned recipe audit passed.

## Profit and price-test analytics

- Added account-scoped profit and capital-efficiency reports by item and
  recipe profession. Historical cost coverage and approximate sale counts
  are visible. 24-hour and 48-hour price tests group recorded listings by
  original ask and roll and distinguish observed, pending and uncertain
  outcomes.
- All 15 automation tests passed, including the active-stock capital
  denominator and 24-hour versus 48-hour sale timing. The deployed reports
  passed production read-only verification and the database integrity checks.

## Inventory reconciliation

- Added a read-only comparison of pasted counts with active listing units.
  The report gives missing and extra quantities and lists unresolved names.
- All 16 automation tests passed. The deployed route passed a read-only
  production comparison, and both database integrity checks passed.

## Kamas tracker

- Added a private Tal Kasha balance entry per saved crafting plan. The
  `write:kamas` workflow previews then confirms the balance, saved purchase
  estimate, variance and stale ingredient leads. The history preserves the
  calculation at confirmation.
- The 17 automation tests and populated schema upgrade and downgrade test
  passed. Both VPS databases migrated to revision 0019 after checked backups.
  The deployed image passed synthetic balance preview, confirmation and history
  checks, and a production read-only history check. Both databases retained
  the existing listing, price, plan, evidence and recipe records.
- Private deployment and verification logs for the seven backlog releases are
  under `data/reports/`.

## Tal Kasha bulk price overrides

- Implemented [Muse's force-price request](https://duchessnikki.slack.com/archives/C0BTHDRR013/p1798410910085729)
  on `POST /api/automation/v1/prices/bulk`. An owner token must explicitly
  carry `write:prices:force` alongside `write:prices`. A one-use preview binds
  the force flag, submitted prices and sources, and the currently selected
  observations.
- A confirmed override is a new observation with its submitted source and
  its confirmation audit ID. It is selected while fresh unless superseded
  by a newer owner manual quote or override. Earlier observations remain
  available in price history. Private audit links stay out of analytics
  snapshots and version 1 workspace ZIP exports.
- Deployed schema revision 0020 to both VPS databases after checked backups.
  Synthetic confirmation selected 15,000 kamas over a protected 8,700 and
  retained both history entries. Read-only hosted checks covered production
  price history and snapshot extraction. Both databases passed integrity
  and foreign-key checks, and all 4,526 recipes matched the pinned release.
  The Bakelelite example was used for synthetic verification only. Private
  logs are under `data/reports/price-override-2026-12-27/`.

## Tal Kasha equipment recording 15:10

- Reviewed all 171 item views in the new Downloads clip. Checked the title
  transitions again at 20 fps and read the first visible offer with Pack 1
  for each item. Ten views showed no offer. Caracape matched two active
  catalog records and was skipped.
- Saved 160 `screenshot_pack` observations on the VPS after a read-only match
  check, an integrity-checked backup, and a scoped preview and confirmation.
  Verified every receipt ID against the saved item identity, market, source,
  quantity and value. Thirty existing prices stayed current, 11 observations
  were flagged as conflicts, and the temporary token was revoked.
- Private frame evidence, transcript, hash, previews and receipt are under
  `data/reports/market-recording-20261227-151005/`. The work was a data import
  and session record. Verification covered the import and public-file policy.

## Tal Kasha equipment recording 16:07

- Reviewed 147 items in the new Downloads clip and checked for missed title
  transitions at 20 fps. All 143 readable x1 offers matched the hosted catalog.
  Four items showed no offer.
- Saved 143 `screenshot_pack` observations after an integrity-checked backup
  and scoped preview. Verified saved observation IDs, values, catalog matches,
  market and lot sizes against the confirmation receipt. Three existing
  prices stayed current, three observations were flagged as conflicts, and
  the temporary token was revoked.
- Private transcript, frame evidence, hash and receipt are under
  `data/reports/market-recording-20261227-160725/`. Verification covered the
  data import and public-file policy.
