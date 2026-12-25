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
