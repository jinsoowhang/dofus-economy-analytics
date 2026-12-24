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
