# Session Notes — 2026-12-22

## List finished equipment from Sales Activity

- The owner looked for an entry point on Sales Activity for gear already crafted
  and approved deploying the change to dofus.duchessnikki.com.
- Added **Add item for sale** above Filter Items. Search uses the existing
  bounded catalog endpoint, with category, available icons and completed-sale
  medians. Changing the query clears the prior selection.
- Quantity defaults to one and supports up to 1,000 copies. The per-copy price
  uses thousands of kamas. The existing Sales batch service saves each listing
  and linked price observation together. The calculator cart stays independent.
- Verified search, selection, validation recovery and two-copy creation against
  synthetic accounts in Chromium at 1440, 390 and 320 pixels. Checks included
  starting from a sold-only view and finding the new rows in Currently Selling.
- Full scripts/check.sh passed with 516 Python tests, 9 seeds and 126 dbt
  build/test nodes, plus lint, formatting, compilation and public-file checks.
- Deployed the reviewed app files to the VPS after checking source parity,
  preserving the previous image and making integrity-checked backups of both
  databases. Verified the authenticated Sales form, live catalog results, JS,
  CSS, health, owner binding and database counts. Public checks returned 200
  for Home, 302 for Sales and 401 for the API. Listing writes were tested with
  synthetic data only. Private evidence is in data/reports/direct-listings-2026-12-22/.

## Add finished inventory to Today's To-Do

- Added **List items from inventory** after marking sales and before choosing
  new crafts. **Add item for sale** links to the form heading on Sales Activity.
  The new task uses its own completion key. Home now has six daily tasks and
  seven on Mondays and Fridays.
- All 120 focused tests passed for Home, daily crafting, accounts, worlds and
  web routes. Ruff and public-file checks passed. The preceding full check ran
  earlier this session. This Home-only follow-up used focused checks.
- Chromium at 1440, 390 and 320 pixels verified existing checkmarks, progress,
  direct and Up next links, manual completion and persistence after reload.
- Deployed the Home service and template after integrity-checked backups.
  Verified authenticated task order, progress total, form link and destination
  on the VPS, plus matching database counts and public login behavior.

## Simplify Sales Activity for a first listing

- The owner found the nine search fields and empty panels distracting in the
  Tal Kasha workspace. Sales Activity now shows the entry form and a short
  instruction before the first listing. Search listings and past sales opens
  on demand. Price, profit and dates have a separate disclosure.
- Chromium checks at 1532, 390 and 320 pixels covered an empty account,
  first listing, populated search, no matches, price ranges and clearing.
  The 177 focused Python tests passed on rerun. One initial calculator
  assertion failed when the synthetic update timestamp preceded the imported
  price by 2.34 seconds. Ruff, formatting and public-file checks passed.
  Used focused checks for this UI follow-up after the earlier full run.
- Deployed after verifying both database backups. Checked the first-listing
  view on Tal Kasha, collapsed search and applied price criteria on Blair,
  asset delivery, login behavior and database counts. Private checks are
  under data/reports/sales-search-2026-12-22/.

## Bring the PC catalog to hosted Tal Kasha

- Ouginak Cloak search exposed a single-item hosted catalog. The owner approved
  migrating the local catalog, recipes and icons while preserving existing sales.
- Backed up both databases, verified the archive, rehearsed on a hosted copy,
  then merged catalog and source tables under a SQLite write lock. Preserved
  Koalak Headgear's existing identity, all three listings and all three linked
  prices. The transfer excluded local benchmark observations.
- Catalog comparison, integrity and foreign key checks passed. Verified 13,462
  available icons, with seven missing from the source cache. Authenticated live
  checks found both items in search with working recipes and icons, three
  active listings totaling 177,000 kamas and a working Blair Sales page.
  Used operational checks for this data migration. No application code changed.

## PC Jeweller recipe research

- Compared hosted ingredient IDs, names, positions, quantities and levels to
  [Dofusdude 3.8.4.9](https://github.com/dofusdude/dofus3-main/releases/tag/3.8.4.9).
  All 734 existing recipes matched. Four level-200 market crafts are missing.
  The fifth additional recipe, Evil Eye Talisman, is outside the market catalog.
- Checked Camate and Pluswan on authenticated PC detail pages. The item preview
  scales to batch quantity. The in-game level range 1–2 excludes level 4 Camate.
  Read-only research used direct comparison and page checks in place of a full
  build. No production writes or application changes.

## Fix bulk Sales form navigation

- The Tal Kasha bulk form buttons submit values in controls named `action`.
  Browser named-property lookup exposes these as a RadioNodeList at
  `form.action`. The shared world-selection handler read that property, then
  assigned `[object RadioNodeList]` as the form target.
- Changed form URL pinning to read/write the HTML action attribute and bumped
  the script URL so browsers load the fix. A Chromium DOM repro confirmed the
  shadowing and preserved the world-pinned bulk URL with attribute access.
  101 focused tests passed. The app and static script passed deployment checks.
- Deployed twice after detecting a stale browser cache URL. The final deployment
  verifies the new cache version on the authenticated Home page, app health,
  both intact databases and normal signed-in routes.
