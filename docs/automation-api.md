# Tal Kasha automation API

Sign in with Google, select Tal Kasha, and open **API Tokens** from the Data
menu. Choose scopes and an expiry when issuing a token. The default expiry is
90 days. Copy the token when it appears and store it in the assistant's
credential store. Revocation takes effect on subsequent requests and before any
pending confirmation can write.

Each token belongs to its issuing account and Tal Kasha. The API uses Bearer
authentication under `/api/automation/v1`. The token can only act on the account's
listings, sales, and plans. Price reads return shared market prices. Export returns
the account's data in the same ZIP format as the Backups page. The settings page
shows the last-used time and 50 most recent requests, with rows changed.

## Curl examples

Save the token in a private variable. The helper supplies the header through
a file descriptor, so the token stays out of the curl arguments and examples.
Programmatic clients should identify themselves with an application-specific
User-Agent when calling the hosted site.

```bash
read -rs DOFUS_API_TOKEN
base=https://dofus.duchessnikki.com/api/automation/v1
dofus_api() {
  curl --fail-with-body --silent --show-error \
    --header @<(printf 'Authorization: Bearer %s\n' "$DOFUS_API_TOKEN") "$@"
}

dofus_api "$base/prices?limit=100&offset=0"
dofus_api "$base/listings?status=active"
dofus_api "$base/listings?status=sold"
dofus_api "$base/recipes?limit=100&offset=0"
dofus_api "$base/restock?limit=100&offset=0"
dofus_api "$base/rankings?limit=100&offset=0"
dofus_api "$base/plans"
dofus_api "$base/export" -o tal-kasha-export.zip
```

Each bulk write requires a dry run. Inspect the result, then send the same
payload with `"dry_run":false` and the returned `preview_id`. A preview receipt
expires after 15 minutes and can be used once. The API rechecks the data under a
write lock. Matching sales rows can apply together, and unmatched rows remain
untouched. Listing previews include cost warnings and show the resulting active listing count.
Confirmed sales and listings record their normal market observations.

```bash
# Price diff, using full kamas and one item per line
dofus_api "$base/prices/bulk" --json '{"dry_run":true,"pasted":"Example Ore - 1250"}'

# Match sales or prepare new listings
dofus_api "$base/sales/bulk" --json \
  '{"dry_run":true,"lines":[{"name":"Example Ring","quantity":1,"price":54000}]}'
dofus_api "$base/listings/bulk" --json \
  '{"dry_run":true,"lines":[{"name":"Example Ring","quantity":1,"price":54000}]}'

# Confirm a reviewed sales preview
dofus_api "$base/sales/bulk" --json \
  '{"dry_run":false,"preview_id":"00000000-0000-0000-0000-000000000000","lines":[{"name":"Example Ring","quantity":1,"price":54000}]}'

# Paste the returned undo_id into the corresponding endpoint
dofus_api "$base/sales/00000000-0000-0000-0000-000000000000/undo" --json '{}'
dofus_api "$base/listings/00000000-0000-0000-0000-000000000000/undo" --json '{}'

# Plan preview and plan-status preview. Confirm each with its own preview_id.
dofus_api "$base/plans" --json \
  '{"dry_run":true,"plan":{"profession":"Shoemaker","current_level":70,"budget":250000}}'
dofus_api "$base/plans/00000000-0000-0000-0000-000000000000/status" --json \
  '{"dry_run":true,"status":"bought"}'
```

| Scope | Endpoints |
| --- | --- |
| `read` | All GET endpoints above |
| `write:prices` | Bulk prices |
| `write:listings` | Bulk listings, listing undo, and listing repricing |
| `write:sales` | Bulk sales and sale undo |
| `write:plans` | Plan creation and status changes |
| `write:kamas` | Record a batch balance entry |

| Status | Meaning |
| --- | --- |
| 401 | Missing, invalid, expired, or revoked credential |
| 403 | Wrong scope or workspace, or account approval required |
| 409 | Missing, used, or stale preview, or an undo conflict |
| 422 | Invalid data |
| 429 | 240 reads and 60 writes per token in one minute, counted separately. Retry after the `Retry-After` interval. |

Errors include a `detail` string or an array of field-validation errors.
Confirmations and immediate undo return `rows_changed` and `audit_id`. Bulk sales
and listing confirmations also return an `undo_id` for the latest operation.

## Tal Kasha listing evidence

Bulk listings accept the existing structured `lines` or a `pasted` string.
Existing lines such as `Example Ring ×2 @ 54000` still work. A listing may add
` | low=56000 | roll=High vitality | observed_at=2026-01-01T12:00:00Z`.
Structured lines use `lowest_ask`, `roll_label`, `ask_observed_at` and optional
`ask_source` (`manual` or `screenshot`). Record the lowest competing per-piece
ask for the same roll. An unlabeled ask is flagged as roll-unknown. Supply
`actual_ingredient_prices` as an optional object keyed by ingredient UUID with
whole-kama purchase prices per unit. Omitted ingredients use trusted quotes.

`POST /listings/{listing_uuid}/reprice` accepts `asking_price` and the same
optional ask and roll fields, with the usual dry run and one-use confirmation.
Use `POST /listings/reprice/bulk` under the `write:listings` scope to reprice
multiple active single-piece listings in Tal Kasha:

```sh
dofus_api "$base/listings/reprice/bulk" --json \
  '{"dry_run":true,"pasted":"Example Ring ×2 @ 54000 | low=56000 | roll=High vitality"}'
```

Use the same paste or structured `lines` as bulk listing, including the optional
comparable ask and roll fields. Actual ingredient prices belong to listing
creation. Each line reserves up to its requested quantity in input order,
oldest listing first. The preview shows listing UUIDs, previous prices, and
shortfalls. If multiple active item identities share the name, use a structured
line with `item_uuid`. Confirm the same input with `dry_run: false` and the
returned `preview_id` to apply the displayed matches together. If the preview
changes before confirmation, the endpoint returns HTTP 409 and requires a new
dry run. Confirmation returns `rows_changed` and `audit_id`.

Both reprice endpoints preserve the original listing date and append price
history. `GET /listing-events` lists private history, including withdrawals and
bulk reversals. Filter to one listing with
`listing_uuid` and page with `offset` and `limit`. New bulk sales default to
an approximate window from each listing's start to batch confirmation. Supply
`sold_at` for a known sale time, or `sold_after` for a narrower window ending
at `sold_at` or confirmation when the exact time is unknown.

A new listing saves an immutable cost snapshot from the recipe and prevailing
ingredient evidence. Equivalent units within one batch share the snapshot.
`GET /listings` provides snapshot status, ingredient evidence, the comparable
ask and its age, forward profit at that ask using current craft cost, and
realized profit from a stored sale cost where available. Existing
`estimated_profit_each` still uses the listing's own price. An incomplete
snapshot has no cost or realized profit. Existing listings and past sales
retain their previous history and are not backfilled. Database-level backups
include the new records. Version 1 workspace export/restore has its existing
scope and does not round-trip these new evidence records.

## Tal Kasha price confidence

`GET /prices` exposes the selected price's source, score, label, age, staleness,
and latest conflict flag. `GET /prices/{item_uuid}/history` exposes the same
assessment per observation, plus current and invalidation status. A conflict
means the incoming price differed from the prior current price by more than 30%.

Manual observations start at 95, completed sales at 90, screenshot packs at 80,
screenshot averages at 60, and online references at 30. Placeholders and
unverified sources start at 10. Confidence drops 2 points per full day after
day 3, to a minimum of 10. Within 14 days, another source category agreeing
within 10% adds 10 points, capped at 100. At 14 days a price is stale. Selection
prefers the highest-scoring fresh eligible price, then falls back to the
newest eligible price when all are stale. Online and placeholder prices stay
outside recipe costing.

A bulk price request accepts either the original `pasted` string with a
request-level `source`, or structured `lines` with optional per-line overrides.
The source defaults to `manual` for older clients. A row with status
`protected` is saved in history, with the higher-confidence price still current.
Repeat the same source tags when confirming the preview.

For an owner-approved correction, send `"force":true` on both the dry run and
the confirmation. The owner must explicitly enable `write:prices:force` on a
token that also has `write:prices`. Review the previous and incoming prices
before confirming the returned receipt. Force applies to every line in the
request and requires an observed source. A confirmed row appears as `forced`
in price reads and history. Its original source and confidence remain visible,
and the earlier observations remain in history. The override takes precedence
for up to 14 days unless a later owner manual quote or confirmed override
supersedes it. The confirmation audit is linked to the saved observation in
SQLite. Full database backups retain this link. Version 1 workspace ZIP
restores retain price values and sources without override priority or audit.

```bash
dofus_api "$base/prices/bulk" --json   '{"dry_run":true,"source":"screenshot_average","lines":[{"name":"Example Ore","price":800},{"name":"Example Fiber","price":120,"source":"screenshot_pack"}]}'
dofus_api "$base/prices/00000000-0000-0000-0000-000000000000/history"
dofus_api "$base/prices/reprice-queue"
```

Recipe and active listing reads include cost confidence and the weakest ingredient.
Incomplete costs include the missing ingredients. The reprice queue ranks
`(100 − confidence) × value at stake`, using the item's unit price times its
ingredient demand in the account's active listings and saved plans. It falls
back to unit price for items without linked demand and reports reasons per row.

Bulk confirmations return one receipt row per saved price, listing, or sale.
`observation_uuid` identifies the exact saved observation and can be looked up
in the item's price history. Each row includes source, confidence, and conflict
and protection flags. Listing and sale receipts also include `listing_uuid`.
The selected observation is `current`. Equivalent observations retained in
history are `recorded`. A row without an applicable observation has a null
observation ID.

## Overall craftable confidence

The Tal Kasha recipe, restock, and ranking reads return `overall_confidence`,
`band`, `tier`, `equipment_confidence`, `ingredient_confidence`, weakest,
missing, and stale inputs, and `top_recheck_gain` per craftable. Restock and
ranking rows follow the existing Out of Stock Items and Best Sellers orders,
support `offset` and `limit`, and include an unpaginated `total`. Rows without
a current recipe have no score. The same badges appear in the Tal Kasha recipe
catalog, daily crafts, profit opportunities, restock, and best-seller tables,
as well as beside the title on each scored item's detail page.

Overall confidence is 50% crafted-equipment price confidence and 50%
ingredient confidence. Ingredient confidence weights each ingredient by its
share of the known ingredient cost, using quantity times unit price. Scores
are recomputed when read and use the existing source, corroboration, age decay,
and 14-day stale rules. Use the current recipe's trusted price evidence first.
A confirmed online quote can supply a low-confidence fallback for this score
only. Game averages, Blair benchmarks, and unconfirmed contributions do not
fill gaps. Financial calculations use the trusted price policy.

Missing components contribute zero when no price evidence is available and
any missing price caps the final score at 40. Missing and stale inputs are
listed explicitly. The displayed whole score rounds half up. Gold is 90–100
and Silver is 80–89, both in the `craft-ready` band. Bronze is 60–79
(`verify`), and Grey is below 60 (`research`). A projected recheck gain
models a fresh manual score of 95 while holding known prices constant.
It reports the largest positive change to the displayed score and accounts
for the missing-input cap. The gain from a missing ingredient is unknown until a unit price makes its
cost share available.

Filter recipes and prices with `?search=Item Name` and listings with
`?item=Item Name`. The filters match case-insensitive name fragments before
pagination. Recipes put exact matches first.

Use `POST /listings/withdraw/bulk` with `write:listings` to withdraw active
single-piece listings. Send `{"pasted":"Item Name ×2 @ 12,000","dry_run":true}`.
Each line matches the item and exact asking price, oldest first. Structured
`lines` can include `item_uuid` to disambiguate names. Inspect the rows for
price mismatches, missing items, ambiguous names, and quantity shortfalls.
To apply the matched subset, repeat the input with `dry_run: false` and the
returned `preview_id`. Confirmation removes the matched active listings and
records withdrawal events in their history.

`GET /restock` lists sold-out craftable items with replacement cost,
confidence and the latest captured comparable ask for the last sold roll.
Ask age is reported separately. When the ask and complete cost are available,
the endpoint calculates net profit with the 2% fee and applies the stockout
quantity rule plus one, capped by ask-price tier. The `buy_list` field is
copyable market-list text for the items on the returned page that pass the
net-profit, ROI and stress-profit gates.

`GET /prices/stale?ingredient_days=7&equipment_hours=24` lists aged quotes
and scores below 80. Ingredient alerts use the quote eligible for replacement
cost. Equipment alerts use the latest captured comparable ask for each roll
and include the craftable confidence score and weakest inputs when available.

`GET /analytics/profit` groups listing outcomes by item and current recipe
profession. It reports sell-through, days to sell, realized profit and profit
per 100 kamas tied up per day. Profit uses historical unit costs and reports
its sample size. The capital denominator includes active listings whose
historical cost is known. Withdrawals count toward sell-through and are
reported separately.

`GET /analytics/price-tests?item_uuid=…` groups listings with a recorded
creation event by original asking price and roll. The 24-hour and 48-hour
cutoffs report sales, listings still active, withdrawals, incomplete windows,
reprices, uncertain sale times, and profit per listing slot. Observations
without historical profit evidence are reflected in the profit sample size.

`POST /inventory/reconcile` compares a full pasted count with the account's
active listing quantities without changing listings. Send
`{"pasted":"Item Name ×2"}`, use `Item Name - 2`, or send structured
`lines` with `name`, `quantity`, and optional `item_uuid`. Unlisted
physical units are `missing_from_listings`. Active listed units absent from
the pasted counts are `extra_listings`. Unmatched names are reported separately.


`POST /kamas` accepts a saved crafting plan UUID as `batch`, before and
after balances, and an optional note. It defaults to a preview. Repeat the
request with `dry_run: false` and its `preview_id` to record one entry per
batch. A positive variance means the spending exceeded the saved purchase
estimate. When the plan has missing quotes, the variance is unavailable.
Overspend entries also flag purchased ingredients whose eligible quotes
were already more than seven days old at planning time. These are leads to
check. Use `GET /kamas` to read the account's entries and saved calculations.
