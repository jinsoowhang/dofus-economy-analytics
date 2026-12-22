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
