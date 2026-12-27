# Session Notes — 2026-12-26

## Tal Kasha bulk repricing

- Implemented [Muse's approved spec](https://duchessnikki.slack.com/archives/C0BTHDRR013/p1798317577488669)
  at `POST /api/automation/v1/listings/reprice/bulk` under `write:listings`.
  It uses the bulk listing paste syntax and optional comparable ask and roll
  fields. Structured lines can specify the item UUID when names overlap.
- The preview allocates active single-piece listings oldest first, reports
  missing and ambiguous names or quantity shortfalls, and reserves each
  listing once. Confirm uses a one-use preview receipt, rechecks the matches,
  and writes the batch and audit together. The existing listing start date and
  cost snapshot stay attached while new price observations and events record
  the changes.

## Verification and deployment

- Deployed the app on the hosted VPS after integrity-checked backups of both
  SQLite databases. The pinned recipe audit matched all 4,526 Tal Kasha recipes.
  Prior listings, prices, plans, listing evidence, and recipes matched the
  backups in both worlds.
- An isolated HTTP check on the deployed image verified oldest-first preview and
  confirmation, comparable ask and roll capture, listing date preservation,
  replay rejection, and Blair isolation. The public HTTPS route returned
  HTTP 401 without a Bearer token.
- The full project check passed with 555 Python tests, nine synthetic seeds,
  126 dbt build and test nodes, SQL lint, and the public-file check.

## Item Search price coverage

- Added four Home-style cards for matching items, priced items and coverage
  percentage, unpriced items, and stale prices. The cards update with the
  existing live search and count all matches before pagination. Each world
  uses the same eligible prices and freshness rules as the rest of the app.
- Chromium checks covered both themes at desktop, 390 px, and 320 px widths,
  including live search updates and card layout. Tests cover paged totals,
  category filters, empty results, and exclusion of invalidated, estimated,
  and other-market prices.
- Deployed to the VPS after checked backups of both worlds. The deployed
  image rendered the correct isolated counts and filtered fragments in both
  worlds. The public Item Search URLs redirected to Google sign-in.
  The pinned audit matched all 4,526 recipes and production records matched
  the backups.
- The full project check passed with 556 Python tests, nine synthetic seeds,
  126 dbt build and test nodes, SQL lint, and the public-file check.

## Tal Kasha online price research

- Checked 39 unpriced ingredients from Price Priorities against FusMarket
  by Ankama ID and server. Two published unit prices passed the existing
  14-day freshness threshold. Recorded only those as low-confidence online
  estimates with their source URLs and observation dates. Stored unit quotes
  as normalized prices because the source did not specify listing lot sizes.
- Took and verified a Tal Kasha SQLite backup. The write transaction rechecked
  for any existing website observation before appending. A post-write
  comparison verified both additions and preservation of prior prices,
  listings, events, and plans. The estimates do not enter trusted craft
  costs or Item Search coverage. Blair was outside the operation.
- No application code changed. Verification focused on the live inserts
  and price selection. Private evidence is in the ignored report directory.

## Tal Kasha market recordings

- The only recording available in Downloads showed Buds. Sampled 37 frames
  at 5 fps and confirmed six distinct x1 offers. Applied the Tal Kasha bulk
  price preview and confirmation with `screenshot_pack` provenance. Verified
  all six observations on the VPS after a checked backup, revoked the
  temporary write token, and sent Muse the receipt. The bark batch remains
  pending its source video.
- Installed the local `dofus-market-recording` skill with a frame sampler and
  evidence, replay, and price verification instructions. The skill validator
  passed. The sampler reproduced all 37 frames and the original recording
  hash, and rejected reuse of its output directory. No app code changed.


## Tal Kasha equipment recordings

- Reviewed two distinct equipment clips at 5 fps and imported 836 and 159
  single-piece observations through the scoped bulk-price API. Each confirmed
  batch was preceded by a checked SQLite backup; receipt observation IDs,
  identities, market, lot quantity, source, and values were verified on the VPS.
- Higher-confidence current prices remained selected for 65 and 38 recorded
  observations; 27 and six incoming prices were flagged as conflicts. Views
  without a readable x1 offer were skipped. Exact-name catalog ambiguity blocked
  Groom Hat, Klime's Boots, Pandawushuka Apprentice Headband, Caracape, and
  Hairy Cloak. No application code or deployment changed. Private frame evidence,
  transcripts, previews, recording hashes, and receipts remain under ignored
  `data/reports/market-recording-20261226-equipment/` and
  `data/reports/market-recording-20261226-next/`.


## Tal Kasha equipment recording 18:26

- Sampled the distinct equipment clip at 5 fps and saved 161 x1 observations
  using scoped bulk previews and confirmations after integrity-checked VPS
  backups. Verified every saved observation ID, identity, source, market, lot
  quantity, and price; revoked the temporary tokens. Sixteen higher-confidence
  prior observations remained current and no incoming price was flagged as a
  conflict. Ten items had no offer; Caracape was not imported because its name
  matches multiple catalog identities. No application code changed. Private
  evidence and receipts are in `data/reports/market-recording-20261226-182617/`.


## Remove Tal Kasha listing limit

- Muse relayed the 182-slot blocker. Jinsoo clarified that the application should
  have no listing limit, rather than raising it to 186. Removed capacity checks
  from creation, bulk previews, duplicate, reopen, and undo; the UI keeps an
  active listing count without a cap or warning. No listings were imported.
- The full check passed: 557 Python tests, nine dbt seeds, 126 dbt build/test
  nodes, SQL lint, and the public-file policy. A regression test confirmed a
  174-to-194 batch, then duplication and reopening above the former limit.
- Deployed the app after integrity-checked backups of both VPS databases. Hosted
  synthetic preview and confirmation passed for 174-to-194; production had 174
  active listings, remained healthy, and previous records were preserved. The
  recipe audit found no differences against the pinned 4,526 recipes. Private
  deployment evidence is under `data/reports/no-listing-cap-2026-12-26/`.
