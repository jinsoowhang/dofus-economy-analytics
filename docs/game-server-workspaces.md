# Game and server workspaces

The website supports modern PC Dofus (Dofus 3, excluding Retro) on Tal Kasha and
Dofus Touch on Blair. Game and Server controls in the shared header apply to every
operational page and API. A browser cookie remembers the selected workspace for
one year. A tab's explicit `world` query parameter takes precedence over that cookie.
Forms also carry their original world, and HTMX/fetch requests carry the same
context, so switching in another tab cannot redirect an old form's write.
Unknown or conflicting explicit selections fail before a database mutation.

## Operational storage

| Selection | Database | Stored price market |
| --- | --- | --- |
| Dofus Touch / Blair | `DOFUS_APP_DATABASE_PATH` (existing default `data/app/dofus_touch.sqlite3`) | Existing `DOFUS_MARKET_CONTEXT`, preserved verbatim |
| Dofus / Tal Kasha | `DOFUS_PC_DATABASE_PATH`, or `dofus_tal_kasha.sqlite3` beside the Blair database | `Tal Kasha` |

These paths must differ. Both databases use the existing Alembic schema. A request
selects a session factory without changing application-wide settings. No existing
item UUID, observation, recipe, listing, or import provenance moves out of Blair.
The existing synthetic test market names and configurable legacy market identifiers
continue to work; the website displays the owner's server name Blair independently.

Today's Crafting Items and the initial Profit Opportunities filters use each
workspace's professions: Hunter, Jeweller, and Shoemaker on Tal Kasha; Shoemaker,
Jeweller, and Tailor on Blair. Explicit filters override these defaults. The full
recipe catalog remains available, and shopping lists use the imported ingredients
for the crafts selected in the calculator.

Calculator carts, calculation selections, pending Sales cleanup, checklist progress,
and table/scroll restoration use separate browser storage keys. Blair retains the
previous keys so existing browser state survives this change. Shared icon filenames
use item UUIDs, which are independent across the databases.

Separate databases deliberately duplicate catalogs if more servers are introduced.
This keeps the existing services, schema, and audit trails isolated without adding
game predicates to every operational query. Additional servers require an explicit
workspace definition and separate database; the selector does not accept arbitrary
database paths. Back up both database files and the separate icon cache. Existing
Touch imports, recipe/catalog sync commands, and screenshot reconciliation still
target Blair. Dofus 3 recipes come from the current completed Dofusdude main-channel
import. Retro has no configured workspace or source. A Retro workspace would
require its own database and recipe import, since Ankama IDs can overlap across
games. A web selection never retargets a background worker or CLI process.

## Modern Dofus source research

Research date: October 17, 2026.

- [Dofusdude's main-channel releases](https://github.com/dofusdude/dofus3-main/releases)
  publish versioned client-derived assets produced with
  [Doduda](https://github.com/dofusdude/doduda). The initial import used release
  [3.7.11.11](https://github.com/dofusdude/dofus3-main/releases/tag/3.7.11.11).
  `MAPPED_ITEMS.json` provides English names, categories, IDs, pods, and icon IDs;
  raw `recipes.json`, `jobs.json`, and `en.json` supply recipe quantities and order,
  professions, and result levels from the same release. This is catalog data,
  not live market-price data.
- The [Dofusdude API](https://docs.dofusdu.de/dofus3/) also provides item, recipe,
  and icon endpoints. A pinned release was selected so related imports cannot
  mix multiple changing game versions or require thousands of per-item requests.
- [Astrub's Tal Kasha market](https://www.astrub.net/tal-kasha/prix-anciens)
  exposes community observations with dates and lot sizes. Research did not find a
  documented bulk export/API appropriate for this importer. No community prices
  were scraped or imported, and no companion/game-client integration was enabled.
- The [DofusDB API landing page](https://api.dofusdb.fr/) currently describes
  noncommercial, attribution/share-alike, and AI-related usage restrictions. It was
  not selected as the new PC catalog source. The existing Touch fallback code was
  outside this change.

Game data and artwork remain the property of their respective owners. Downloads,
normalized operational records, and icon caches remain ignored local artifacts;
no upstream game records are added to public fixtures.

## Importing and refreshing Dofus

```bash
uv run dofus-sync-pc
uv run dofus-sync-pc --benchmark-touch
# Reuse a previously downloaded release without fetching catalog JSON:
uv run dofus-sync-pc --source-directory data/raw/dofus_pc/3.7.11.11 --skip-icons
```

The command migrates only the PC database, resolves the latest release once, and
caches all required assets under that version in ignored `data/raw/dofus_pc/`.
It validates the source before catalog writes, then imports catalog rows and
recipes in one transaction. A content checksum makes an identical import a no-op;
changed releases append source/recipe provenance while preserving item UUIDs,
price observations, and Sales history. To repair incorrect local rows using
the same pinned release, rerun with `--refresh`. Each completed import replaces the
active PC recipe set, so a retired recipe remains in history and drops out of
current recommendations and craft costs.

PC item identity uses `identity_category = dofus:<Ankama ID>`, with the unmodified
English category kept separately for display. Distinct official same-name variants
remain distinct; recipes join exact official IDs. Equipment, consumable, resource,
and cosmetic categories are in scope; recipes involving out-of-scope IDs are
counted and skipped. Missing English identities are retained as rejected source
records with validation messages. Invalid quantities or inconsistent recipes abort
the import before catalog writes. Raw payloads preserve release and source fields.

The existing `touch_catalog_*` visibility columns retain their historical schema
names. In the independent PC database, they record PC release membership: present
official IDs are verified and IDs missing from a later release are excluded with
a PC-specific reason. Prior source rows and history remain available for audit.
Recipe profession requirements use explicit `requiredProfessionLevel` provenance
derived from the PC recipe's `resultLevel`, up to level 200. Touch continues to use
its existing ingredient-slot rule. Website filters and calculators use these same
requirements.

The icon archive comes from the same pinned release. Only matching regular PNG
members are read; archive paths are never extracted. Missing icons are reported
without blocking the catalog.

## Verifying a pinned release

Compare the active catalog with the same client data used to import it. Use
`--verify` to record verification after a full match.

```bash
uv run dofus-audit-pc-recipes --pinned-release data/raw/dofus_pc/3.8.4.9
uv run dofus-audit-pc-recipes --pinned-release data/raw/dofus_pc/3.8.4.9 --verify
```

Before changing the pin, compare the old and candidate artifacts. This produces
a reviewable JSON diff covering additions, removals, names, professions,
levels, and ingredient IDs, names and quantities. It uses neither app database.

```bash
uv run dofus-audit-pc-recipes --previous-release "$OLD_RELEASE" \
  --pinned-release "$CANDIDATE_RELEASE" > data/reports/pc-release-changes.json
```

Item details show the pinned version and verification date. A change to the
recipe or its item names clears verification until the recipe passes the pinned
audit. Unverified PC recipes stay out of recipe costs, profit and crafting
recommendations. Catalog renames retain the Ankama item identity and therefore
retain the linked price observations and listings. The
[VPS deploy workflow](vps-deployment.md#start-and-connect-https) checks the
entire active release before switching the app.

## Auditing Dofus 3 recipes

```bash
uv run dofus-audit-pc-recipes > data/reports/pc-recipe-audit.json
uv run dofus-audit-pc-recipes --item-id 2809 --item-id 9159
```

The audit reads the configured Tal Kasha database in SQLite read-only mode and
compares its current recipes with [Teckium's Dofus 3 Job XP data](https://teckium.fr/en/dofus-3-job-xp/).
It joins by Ankama ID and compares English names, professions, required profession
levels, and ingredient IDs, English names and per-craft quantities. Ingredient
order is ignored. The JSON report records the comparison time, local release and
a checksum of the Teckium snapshot, which has no release tag. An optional
`--source-directory` accepts a saved set of English Teckium job JSON files
(`metiers.json` and each listed profession's `<id>.json`).
Each `--item-id` narrows the report to a specific output. Differences exit with
status 1 and include both values. An item absent from one of the sources is a
coverage gap, which can reflect market or profession scope as well as game updates.

Item detail and its API expose the source, release and date the recipe was
validated and imported from that release. Item detail shows the stored per-craft
recipe quantities next to the scaled preview.

## Starting price benchmarks

`--benchmark-touch` reads the current valid Blair price for exact normalized names
with matching categories, requiring a unique name in both active catalogs. It
preserves lot quantity, lot total, original observation time, and source observation
UUID in the new record's note. Source is `touch_blair_benchmark`, and the PC market
is `Tal Kasha`. It creates no Sales listings and never copies Touch recipes.

Every Dofus page identifies possible Touch benchmarks and their effect on cost,
profit, and recommendations. Item detail identifies an active benchmark explicitly;
the API's current-price response includes its source. Unmatched items stay unpriced.
Entering a current Tal Kasha observation uses the existing append-only workflow.
The usual timestamp ordering still applies: a deliberately backdated observation
does not supersede a more recent benchmark. Re-running the seed never overwrites
an item with any existing PC price history, even invalidated history.

## Analytical publication

BigQuery Sync reads only the currently selected database. Blair retains its
existing dataset names; PC uses the same configured base names with
`_dofus_tal_kasha` appended, preventing one world's latest snapshot manifest from
replacing the other world's analytical source. Each workspace has its own process
local sync state. No cloud dataset was created by this local implementation.

The snapshot contract and dbt model graph are unchanged. To publish PC snapshots,
provision the separate datasets and grant the loader access, then configure a
separate dbt target/source dataset for that workspace. Existing hosted dbt jobs
remain Blair's jobs until explicitly configured otherwise. The CLI loader's default
is still Blair; preview PC explicitly with:

```bash
uv run dofus-load-bigquery --database-path data/app/dofus_tal_kasha.sqlite3 --dry-run
```

## Tal Kasha Crafting Planner

Open **Item → Crafting Planner**. Enter a profession, confirmed level, and budget
in full kamas. Enter total profession XP if known. An empty XP field starts the
estimate at the beginning of the entered level. A step above that level is a
projected unlock and requires an in-game level check before crafting.

Automatic plans prefer positive margins and variety among affordable recipes
with verified ingredients and complete prices. The default limit is three per
recipe, with up to 200 crafts per plan. The Resource Market filter classifies
ingredients by the pinned client catalog, which does not guarantee market stock.
A dungeon-boss flag means at least one recorded source is a dungeon boss.
Substrate-heavy means two or more substrate units per craft. Sale estimates use
the lower of the cheapest active listing and the median completed sale when both
exist, or the currently observed product price when neither exists.

Use Recipe and inventory options to include or exclude exact names, enter owned
stock, or request an exact quantity such as `Koalak Belt - 5`. Exact plans can
include below-cost or unpriced items with warnings. Their shopping subtotal
excludes missing prices, and the remaining budget stays unknown until those
prices are supplied. Saved plans belong to the signed-in account. Their status
is tracked independently of listings, sales, inventory, and price observations.

For a new pinned release, acquire `items.json` and `dungeons.json` from the same
Dofusdude release, then generate the planner metadata. The builder checks their
release checksums and associates the result with the recipe import checksum.

```bash
uv run python -m dofus_touch_economy.planner_metadata data/raw/dofus_pc/3.8.4.9 data/app
```

For VPS deployment, place the derived JSON beside the Tal Kasha SQLite database
and make it readable by app UID 10001. Keep the original artifacts and the
derived catalog outside Git. The planner refuses to use metadata from a different
active release.

## Tal Kasha bulk sales and listing safety

Open **Sales → Paste sales or listings**. Enter one line per sale or proposed
listing in full kamas, such as `Item Name ×3 @ 67,000`. The alternative
`Item Name - 3 - 67000` format also works. Mark-sold previews match the exact
item name and per-piece asking price, taking the oldest matching active rows
first. Short and unmatched lines remain in the receipt and are skipped in
their entirety. Confirming rechecks the preview under a SQLite write lock.

Tal Kasha listing forms and the recipe calculator open a review before
creating listings. Review shows craft cost, per-piece and total margins,
missing ingredient prices, and price differences from current listings or
the most recent sale. The slot counter warns at 170 and creation is blocked
over 182. The capacity check also covers reopening or duplicating listings.

Bulk receipts are private to each account. Undo applies to the latest
confirmed batch if its listings still match the recorded state. It restores
marked-sold listings or removes unchanged listings made by that batch.
Observations made by the undone operation are audit-invalidated. An undo
that would exceed the selling cap leaves the batch intact.
