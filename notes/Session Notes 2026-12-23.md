# Session Notes — 2026-12-23

## Dofus 3 recipe provenance and audit

- Compared the original local 3.7.11.11 Tal Kasha dataset with the English
  [Teckium Dofus 3 Job XP](https://teckium.fr/en/dofus-3-job-xp/) data. All 720
  Shoemaker recipes agreed, including Chafeerce Belt, Pippin Bloopts, the regular
  and royal Blop belts, Slimming Belt, Seemyool Boots, and Aerdala Geta.
- Refreshed the local Tal Kasha database from the pinned
  [Dofusdude 3.8.4.9 release](https://github.com/dofusdude/dofus3-main/releases/tag/3.8.4.9)
  after verifying an online backup. The release contains 4,526 market recipes.
  Earthquake Shard now uses 10 Ordinary Soul Splinters in place of an Ironing
  Board. Integrity and foreign-key checks passed, and sale and price rows matched
  the backup. The hosted database was outside the local refresh.
- Compared 4,162 overlapping recipes after the refresh. Ingredient identities,
  English ingredient names, quantities, professions, and required levels all
  matched. Three output names differ and the app uses the pinned client names.
  The report also lists 364 app-only recipes and 44 Teckium-only output IDs
  outside the market catalog. The 15 targeted checks returned no differences.
- Current PC recipe reads use the latest completed PC batch, including when
  newer foreign rows exist or an earlier PC recipe has been retired. Touch has
  its own workspace, and Retro has no configured source. Item detail and its
  API expose recipe provenance. The UI separates the per-craft recipe from the
  scaled preview. Added the read-only `dofus-audit-pc-recipes` command and a
  `dofus-sync-pc --refresh` option for repairs on the same release.
- Exercised the item page and API for Chafeerce Belt, Pippin Bloopts and
  Earthquake Shard against the refreshed database. Local audit reports are
  under `data/reports/dofus3-teckium-*-2026-12-23.json`.
- `./scripts/check.sh` passed with 519 Python tests, 9 dbt seeds, 126 dbt
  build and test nodes, plus lint, formatting, compilation and public-file
  checks.

## Hosted rollout and price quality

- Muse verified Chafeerce Belt and Pippin Bloopts on hosted Tal Kasha after
  deployment of 3.8.4.9. The hosted release sync appended catalog and recipe
  records. A concurrent manual price entry triggered the first deployment's
  exact row-count guard. Verified all earlier records were present before
  retrying with an append-aware check. Authenticated item pages and APIs also
  verified Earthquake Shard. Both world backups passed integrity checks.
- Current cost and profit calculations exclude explicit game averages and
  Touch benchmarks. Tal Kasha also excludes unverified imports and legacy
  non-owner entries. New observations can be confirmed by their recorded
  contributor without relabeling old data. The hosted source inventory had
  owner-attributed manual and completed-sale observations only. Added migration
  0013 to retain contributor confirmation without changing existing values.
- Missing Prices groups by normalized name, filters by profession and required
  level, and displays the summed quantity for one of each matching recipe.
  Bulk entry accepts full kamas, previews the changes, and appends a single
  atomic batch only if the preview is still current. Sales Activity, Price
  Review and the calculator submit full kamas. Legacy marked forms remain
  compatible.
- Chromium at 1440 and 390 pixels exercised preview, save, and full-kama
  listing creation with synthetic records. Focused tests cover world
  isolation, legacy estimates, source priorities and price changes between
  preview and save.
- Deployed the price-quality app after integrity-checking both backups. Both
  hosted databases migrated to 0013. Compared preexisting listing and price
  values with the backups and found zero changes. Authenticated Missing Prices
  and listing pages worked on both worlds. Public requests returned 200 for
  Home, 302 for Missing Prices, and 401 for the API without a login. The new
  confirmation field stays operational and off the analytical snapshot.
- Full `./scripts/check.sh` passed with 523 Python tests, 9 seeds, and 126
  dbt build and test nodes. Chromium also verified the calculator's full-kama
  projected-sales calculation.

## Muse recheck of pricing screens

- Muse found old thousands-of-kamas guidance and outdated Blair benchmark copy
  after the first price-quality rollout. Converted remaining pricing screens
  and Sales price filters to full kamas. Legacy marked inputs still convert at
  the request boundary. Removed the unused craftable-item price-unit lookup.
- Corrected the Tal Kasha banner and added a stale and estimate status table to
  Missing Prices. It uses the same selected recipe range and price provenance as
  costing and retains the existing copyable list of ingredients needing prices.
  Item detail and Recipe Calculator explain the 14-day cutoff and exclusion.
- Chromium at 1440 and 390 pixels verified labeled stale and estimated
  ingredients, bulk preview and save, full-kama listing entry and the
  calculator's projected sales on synthetic records.
- Deployed after backing up both hosted databases. Authenticated reads verified
  full-kama pricing screens in both worlds and the corrected Tal Kasha banner.
  Tal Kasha had no stale or estimated ingredient rows in its live level 1–200
  review. The app displayed that state explicitly. Previously stored listing
  and price values matched both hosted backups. Replied to Muse with the
  location of the new status table and the verification results.
- `./scripts/check.sh` passed with 525 Python tests, 9 dbt seeds, and 126
  dbt build and test nodes. SQL lint and the public-file check passed.

## Hosted level 60–80 recipe recheck

- Muse confirmed the pricing rollout and asked to audit reported discrepancies
  on Ab'ho Ring and Feudala Geta, plus Shika's Ears and Ourobubble Ring.
- Verified the rendered Tal Kasha item pages, authenticated item API responses,
  and active 3.8.4.9 recipe rows for all four. The read-only hosted comparison
  with Teckium found 338 exact matches, two output-name-only differences, 12
  hosted-only recipes, and zero ingredient, profession, or required-level
  discrepancies among the 340 shared recipes in the level 60–80 range.
- Replied in both discrepancy threads with live item links and per-craft
  quantities. Asked for the exact URL and ingredient screenshot if the report
  recurs. No app or database changes. Scoped verification was the hosted audit
  and `git diff --check`. Evidence is in
  `data/reports/muse-recipe-recheck-2026-12-23/report.json`.

## Pinned recipe verification

- Muse requested a full hosted recipe comparison with the pinned Dofus 3
  release, a visible verification badge, and a release change report. Added
  a deploy gate that compares output names, professions, required levels,
  ingredient IDs, stored and displayed names, positions, and quantities.
- Migration 0014 records per-recipe verification and clears it when a recipe,
  source row, ingredient row, or referenced name changes. Unverified Tal
  Kasha recipes are excluded from current planning and costs, and stored
  sale snapshots remain intact. Item identities stay stable through renames.
- The full 3.8.4.9 comparison matched 4,526 hosted recipes with no differences.
  Feudala Geta uses 10 Morello Cherry Koalak Hair. The release-to-release
  report for 3.7.11.11 to 3.8.4.9 found 29 affected item IDs. Regression
  fingerprints cover seven requested recipes without tracking upstream rows.
  A synthetic corruption test verifies that mismatched recipes fail the audit
  and are hidden from planning and costing.
- The first gate invocation rejected an incorrect release mount before the app
  was switched. Retried with the pinned assets and verified all seven badges
  and the Tal Kasha recipe API. Private audit evidence is under
  `data/reports/pinned-recipe-guarantee-2026-12-23/`.
- Full `./scripts/check.sh` passed with 527 Python tests and 126 dbt build
  and test nodes. Read-only comparisons with the production backups found
  zero changed or missing prior price observations and sales listing rows in
  either world.

## Tal Kasha Crafting Planner

- Added a verified-recipe planner for a profession, confirmed level, optional
  total XP and target level, budget, recipe limits, resource-market catalog
  filtering, and owned ingredients. Projected unlocks are labeled separately.
  Spending uses trusted ingredient prices and the estimated market margin uses
  current listings, completed-sale medians, or observed product prices.
- Added exact recipe quantities, grouped two-line lists, missing-price marks
  and separately reported unknown costs, plus flags for below-cost crafts,
  dungeon-boss drops, and substrate-heavy recipes. Planner metadata is derived
  from the pinned client assets; the original and derived data stay outside Git.
- Saved plans belong to their account and track planned, bought, crafted, and
  listed status. Migration 0015 adds a separate table. Sales, listings, and
  price observation workflows remain independent.
- Chromium verified the projected level sequence, exact missing-price shopping
  list, plan save and status, desktop and mobile widths, and world separation.
  The hosted rollout's pinned gate passed all 4,526 recipes. An authenticated
  preview matched all eight Koalak Belt and Pippin Bloopts quantities. A
  read-only Shoemaker 70 preview targeting 76 stopped at projected level 72
  after three crafts with the current prices, with no premature level unlock.
  Existing prices and listings in both hosted worlds matched their backups.
- Full `./scripts/check.sh` passed with 531 Python tests, 9 seeds, and 126
  dbt build and test nodes.

## Tal Kasha bulk sales and listing safety

- Added paste previews for marking sales and creating listings. Confirmation
  recalculates the preview in a write transaction, applies exact matches
  atomically, and records a private audit receipt. Undo restores original
  listing values and invalidates price observations generated by that operation.
- Listing review shows below-cost losses or names missing ingredients. It flags
  different active prices and prices more than 50% away from the last sale.
  The capacity tracker warns at 170 and blocks writes above 182.
- Migration 0016 deployed with a backup and the pinned audit passed for all
  4,526 recipes. Live read-only previews showed 154/182 active slots and an
  Ab'ho Ring loss of 7,814 kamas per piece at 19,000. The exact Gadjet's Belt
  and Coral Ring examples matched one each, while Koalak Belt had no eligible
  live row at 67,000. Isolated tests covered all five exact matches, rejection
  of a 30-slot add at 154, and undo with original dates and prices.
- All saved price and listing rows in both hosted worlds matched their
  backups. The full check script passed with 534 Python tests, 9 seeds, and
  126 dbt build and test nodes. Desktop and mobile browser checks passed.
