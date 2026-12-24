# Session Notes — 2026-12-24

## Workspace exports and backups

- Implemented the Data Export / Backup spec moved ahead of analytics in
  [#dofus-touch](https://duchessnikki.slack.com/archives/C0BTHDRR013/p1798129728794929).
  Backups offers a ZIP with four CSVs and one versioned JSON. The ingredient,
  listing, sold-history, and planner screens also link to standalone CSVs.
  Downloads scope prices to the signed-in contributor and private sales and plans
  to the signed-in owner. The active workspace determines the source database.
- Restore accepts a previous ZIP or its JSON up to 16 MiB. The preview reports
  new, changed, unchanged, and protected records. Confirmation rechecks the
  preview under a write lock and applies changes together. Older observations
  retain their dates. An explicit Prices opt-in can append an older value as a
  new manual observation, and the same restore avoids a duplicate.
- Hosted startup checks for daily account snapshots and retains up to 30 UTC
  dates. Operator backups use SQLite's online backup and integrity check for both
  worlds before a deployment with writes. Hosted Alembic also takes a backup
  before running against an existing database.
- `./scripts/check.sh` passed with 539 Python tests, 9 dbt seeds, 126 dbt build
  and test nodes, SQL lint, and the public-file check. Hosted-security and backup
  tests also passed after the upload-size guard was added. Chromium exercised ZIP
  download, the restore preview at 1440 px and 390 px, explicit price restore,
  and repeated-file handling with synthetic data.
- Deployed after integrity-checking pre-update copies of both databases. The
  pinned recipe audit passed for all 4,526 Tal Kasha recipes. On the hosted app,
  today's daily snapshots and fresh ZIPs previewed zero changes in both worlds.
  Tal Kasha's ZIP held 173 priced ingredients, 142 active listings, and 55 sales.
  Blair's held 733 priced ingredients, 203 active listings, and 827 sales.
  Cross-workspace uploads were rejected, and a signed-out download redirected
  to sign-in. Compared the complete pre-existing listing, price, and plan rows
  with the production backups and found no differences. Restore writes were
  exercised with synthetic records. Private deployment evidence is under
  `data/reports/workspace-backups-2026-12-24/`.

## Tal Kasha assistant API tokens

- Implemented the [API Token Access spec](https://duchessnikki.slack.com/archives/C0BTHDRR013/p1798130212756079).
  The Data menu's API Tokens page issues scoped, expiring credentials once,
  displays last use and recent audit rows, and revokes credentials. The API is
  restricted to the token owner's Tal Kasha workspace. Migration 0017 stores
  token hashes and audit data separately from the exportable economy records.
- Exposed current prices, active listings and sales, verified recipes, plans,
  and the backup ZIP. Bulk price, sales, and listing writes use the existing
  previews and checks. Confirmation consumes a token-bound preview receipt and
  writes the row count to the same transaction. Plan creation and status
  changes also use preview receipts. Google session authentication continues to
  govern the UI and the original API.
- Focused tests covered preview, confirm, undo, replay rejection, account
  isolation, scope rejection, expiration, revocation, throttling, listing
  cap and warnings, plan status changes, and the export.
- `./scripts/check.sh` passed with 542 Python tests, 9 dbt seeds, 126 dbt
  build and test checks, SQL lint, and public-file policy. Both production
  databases were backed up before migration 0017, and the pinned recipe gate
  passed for all 4,526 Tal Kasha recipes.
- Hosted verification exercised the public TLS gateway with a temporary
  token, then revoked it and checked immediate rejection. The edge rejected
  Python's default HTTP user agent. The verifier succeeded using an
  application-specific User-Agent. Confirmed Bearer reads and export,
  wrong-scope and Blair rejection, and Google authorization on the settings
  page and original API. The Terrdala Geta ×1 at 54,000 kamas example matched
  in a live dry run. The spec supplied one line from the 12-sale batch.
  Confirmation and undo were verified with synthetic data. All earlier
  production price, listing, and plan rows matched their deployment backups.
  Private deployment evidence is under `data/reports/automation-api-2026-12-24/`.

## Tal Kasha price confidence

- Implemented the [API-first price confidence spec](https://duchessnikki.slack.com/archives/C0BTHDRR013/p1798133003687679).
  Tal Kasha uses the shared selector for current operational prices and
  costing. It ages scores after day three, marks quotes stale at 14 days,
  and applies one boost for a distinct corroborating source within 10%.
  A protected screenshot price is still stored as an observation. Blair
  retains its existing price selection.
- Bulk prices accepts request-level and per-line source tags and reports
  protected rows and discrepancies over 30%. The API shows scored history,
  recipe cost confidence, the weakest priced ingredient, and an explained
  reprice queue ranked by value exposed. Current listing margins use
  the same costing basis. Existing sales retain their stored cost snapshots.
- Muse confirmed the 14-day cutoff, source-category independence, stale
  fallback order, and per-item queue reasons. We reconciled five screenshot
  audit batches against exact write windows, row counts, and item values.
  Muse also confirmed the accented Purple Mégabwork Leather pack quote and
  the 22,997 Primary Forest Substrate screenshot average. The 42,999 restoration
  and the other manual rows retain their manual tags.
  [Muse's correction](https://duchessnikki.slack.com/archives/C0BTHDRR013/p1798133819772059)
- `./scripts/check.sh` passed with 544 Python tests, 9 dbt seeds, and 126 dbt
  build and test checks. Synthetic tests exercised screenshot protection,
  saved history, ageing, corroboration, weakest ingredient confidence, and
  queue ordering. The cross-account sharing fixture now uses an asking price
  close enough to corroborate the preceding sale.
- Deployed with integrity-checked backups of both databases and a clean audit
  of all 4,526 pinned Tal Kasha recipes. Backfilled only the source field for
  114 screenshot averages and 18 screenshot packs. A transaction comparison
  verified every other price field. Existing listings and plans matched the
  backups, and the Blair database was outside the backfill.
- Verified the 22,997 observation is in history with the screenshot-average
  tag while 42,999 is still current as manual. A live API dry run returned
  `protected` and flagged the conflict. Also checked a page of 100 sorted
  reprice rows and 82 complete recipe cost confidence responses, and verified
  the automation API rejects Blair. Private deployment evidence is under
  `data/reports/price-confidence-2026-12-24/`.

## Price observation receipts and second screenshot backfill

- Muse verified price confidence live and relayed the approved receipt and
  source-tag follow-ups. Matched the four December 24 09:32 Pacific batches
  to 84 Tal Kasha observations. After making integrity-checked backups,
  retagged 14 pack prices and 70 screenshot averages. The transaction verified
  the complete price table apart from the approved source updates.
  [Slack follow-up](https://duchessnikki.slack.com/archives/C0BTHDRR013/p1798134456003459)
- Bulk confirmation rows now include the persisted observation UUID, source,
  confidence, and protection and conflict flags. Listings and sales include
  their listing UUID. Multi-quantity listing receipts identify each saved
  observation separately. Completed sales point to the new sale observation
  and preserve the existing undo links.
- Focused tests exercised observation UUID lookups in history, protection in
  price receipts, multiple equivalent listings, and the exact completed-sale
  observation invalidated by undo.
- `./scripts/check.sh` passed with 544 Python tests, 9 dbt seeds, 126 dbt
  build and test checks, SQL lint, and public-file policy. Deployed with
  verified backups and a clean audit of all 4,526 pinned Tal Kasha recipes.
  Hosted API checks found Tynril Pistil current at screenshot-average
  confidence 60 and Tourmaline current at pack confidence 80, verified the
  new receipt preview fields, and confirmed Blair rejection. Confirmation
  writes were exercised with synthetic records. The production deployment
  preserved prior listings, prices, and plans after the source-only backfill.
  Private evidence is under `data/reports/observation-receipts-2026-12-24/`.

## Backup navigation

- Moved Backups into the Data menu. The page marks Data and Backups active,
  and the link carries the selected workspace for both Blair and Tal Kasha.
- `./scripts/check.sh` passed with 546 Python tests, 9 dbt seeds, 126 dbt
  build and test checks, SQL lint, and the public-file policy check.
- Deployed `fc7e9aa` after taking SQLite backups for both workspaces and
  matching all 4,526 pinned Tal Kasha recipes in a read-only audit. Verified
  the Data menu and active Backups link on the hosted app in both workspaces.
  The public home returned 200 and signed-out Backups redirected to sign-in.
- Jinsoo confirmed the delivery workflow. Deploy app changes, verify them on
  the hosted VPS, and push completed project commits to `origin/main`.
