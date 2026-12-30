# Memory

**Last updated:** 2026-12-22

## Dofus Economy Analytics

- December 29 the 18:11 Miscellaneous Resource clip added 418 verified Tal
  Kasha x1 observations. The import completed 176 of the 178 targeted recipe
  cost estimates, and 101 showed positive margin after the sale fee at saved
  prices. Waddict Bar had no offer and still blocks the other two. Evidence
  and receipt are under `data/reports/market-recording-20261229-181156/`.

- December 29 Tal Kasha price-coverage analysis counted a recipe as unlocked
  when it had a sale quote and all missing trusted ingredient prices belonged
  to one resource-market category. At profession levels 169 Tailor, 102
  Shoemaker, and 92 Jeweller, Miscellaneous Resource led with 178 recipes.
  Use a fresh hosted snapshot to refresh this ranking as prices change.
  For follow-up categories, model completed categories as priced for coverage
  and treat profit-room counts as upper bounds until those prices are known.

- December 29 the 17:56 Tal Kasha equipment clip added 91 verified x1
  screenshot-pack observations. Royal Mastogob Belt and Watring were cheaper
  than in the 17:30 clip. The hash, transcript, and receipt are under
  `data/reports/market-recording-20261229-175644/`.

- December 29 the 17:30 Tal Kasha equipment clip added 137 verified x1
  screenshot-pack observations. Five higher-confidence prices stayed current.
  Cloakscreen shows the level 128 cloak, but the name-based bulk price
  endpoint matches both Cloakscreen catalog identities. The recording hash,
  transcript, and receipt are under `data/reports/market-recording-20261229-173015/`.

- December 26 the Tal Kasha app removed its selling cap entirely. Active listing
  counts remain visible; creation, bulk preview, duplication, reopening, and
  undo no longer block at a capacity threshold. The warning threshold was also
  removed. Existing game listings are not automatically imported.

- December 26 the 18:26 Tal Kasha equipment clip added 161 verified x1
  screenshot-pack observations after checked backups and scoped previews.
  Sixteen prior higher-confidence prices stayed current; Caracape remained
  ambiguous. Recording hash, transcript and receipts are private under
  `data/reports/market-recording-20261226-182617/`.

- December 26 two Tal Kasha equipment recordings were sampled at 5 fps and
  imported through scoped automation previews. Saved 836 and 159 x1 price
  observations, respectively, after integrity-checked backups. Higher-confidence
  prices remained protected. Exact-name ambiguity prevented five equipment
  offers from being imported; retain frame evidence and receipts in ignored
  `data/reports/market-recording-20261226-equipment/` and
  `data/reports/market-recording-20261226-next/`. The recordings are distinct;
  do not replay them without checking their hashes and receipts.

- **Touch / Blair now writes to the VPS.** On October 20 the owner requested
  their sales-backed Touch data on the hosted site. Transferred a fresh,
  integrity-checked online backup to
  `/var/lib/dofus-touch-economy/dofus_touch.sqlite3`, preserved the hosted Google
  account registry and verified owner binding, and switched the production mount.
  Every operational table/field matches the local snapshot: 827 sold, 203 active,
  3,050 price observations, 11,400 items, and 7,847 recipes at cutover. Transferred
  and hash-verified 11,390 Touch icons; ten were already missing locally.
  Screenshot catch-up must now plan, back up, rehearse, and write through the
  existing private SSH/container workflow against this authoritative VPS Touch
  database. The local Touch database is a retained pre-cutover copy, not another
  writer; no cross-host synchronization exists. No Slack worker or cloud sync was
  enabled. The December 22 PC catalog merge is recorded below.
  SMTP is still unconfigured and does not block the
  approved owner's access to their data. Private cutover/rollback evidence lives
  under `data/reports/vps-touch-cutover-2026-10-20/`.

- December 22 PC recipe audit compared the hosted Tal Kasha rows against Dofus 3.8.4.9. All 734 Jeweller recipes and 3,958 ingredient slots matched. Four level-200 market crafts were missing from the earlier import. Item detail multiplies the Quantity column by Craft Quantity, which defaults to five for inexpensive crafts.
- December 22 PC recipe audit compared the hosted Tal Kasha Jeweller rows with
  Dofusdude 3.8.4.9. All 734 stored recipes matched (3,958 ingredient slots).
  Guira Seal, Ninma Finery, Ninma Ring and Eresh Finery were missing. Item detail
  scales the Quantity column to Craft Quantity, often five for inexpensive crafts.

- December 22 Tal Kasha now uses the VPS for live listings and prices. The
  local PC catalog was merged into the hosted database after backup and rehearsal.
  The manual Koalak Headgear retained its hosted identity and acquired the
  matching catalog metadata and recipe. Local PC item IDs can differ from hosted
  IDs. Use the hosted database for future updates. It has 13,469 items, 4,501
  recipes and 13,462 cached icons. The 700 optional Blair estimates stayed local.
  Private migration evidence is under `data/reports/tal-kasha-2026-12-22/`.

- October 20 pre-cutover read-only hosted/local parity check: all 110 application,
  migration, and deployment files match by SHA-256. Hosted app and public pages are healthy,
  but both hosted worlds then had zero items, prices, recipes, and Sales rows in
  disposable login-check state. Touch's later production cutover is recorded above.
  Matching source alone does not imply matching data.

- October 20 public sign-in redesign uses forest green, ivory, gold, original
  inline SVG crafting/coin artwork, and a clearly illustrative ledger beside the
  Google sign-in panel. Mobile puts sign-in before the decorative story panel.
  Google logo/button treatment follows its official HTML configurator. All new
  styles are scoped to `.landing`, preserving About/Privacy styling. No external
  assets/scripts, new public routes, CSP changes, or login-flow changes were needed.
  Only `deploy/public/index.html` and `public.css` were deployed; app/gateway
  containers, runtime configuration, and production data were untouched. Signed-in
  `/` continues to private Home; sign out to see the redesigned entry page.

- October 20 workspace redesign extends that identity through the shared app
  layout, navigation, Home, forms, tables, recipes/calculator, reports, Dashboard,
  About/Privacy, and pending/denied access pages. Headers expose Light/Dark/System;
  System follows OS changes, explicit choices override the OS and persist in the
  browser, and open tabs synchronize. `dofus-economy-theme` is a browser-wide
  appearance preference with no private account data; existing private browser
  state remains account/world-scoped. The script runs before CSS to apply the
  saved theme on first paint and works for the current page when storage is blocked.
  Canonical `static/theme.js` loads through `/static/` locally and a dedicated
  exact public `/theme.js` route on the VPS. The static service mounts it read-only
  at `/etc/dofus-theme.js` and serves an explicit Nginx alias; do not nest a new
  file mount under its read-only public directory. Public CSP allows same-origin
  scripts without inline/external script access. Other operational assets remain
  authenticated/approved. Production databases, owner registry, gateway, runtime
  configuration, certificate, and nine unrelated proxy hosts were preserved.
  The website remains `dofus.duchessnikki.com`; `dofus.nikki.com` redirects elsewhere
  and was not treated as authorization for DNS or OAuth-hostname changes.
  Private browser/proxy/deployment evidence is under
  `data/reports/workspace-design-2026-10-20/`.

- October 20 GitHub publication separates the Touch production-cutover record,
  public sign-in redesign, and app-wide redesign/theme support into three atomic
  commits targeting `origin/main`. The intermediate sign-in commit passes 61
  focused tests from an independent index snapshot. A fresh full check passes
  515 Python tests and all 126 dbt build/test nodes. The final application retains
  its passing 152 browser layout cases and verified production theme behavior.
  Source publication does not replace operational state or redeploy the website;
  databases, icons, credentials, screenshots, and private reports remain ignored.
  Publication checks and the push result are retained under ignored
  `data/reports/github-publication-2026-10-20/`.

- The owner requested renaming the repository and local project to
  `dofus-economy-analytics`. GitHub is now
  `jinsoowhang/dofus-economy-analytics`, and `origin` uses the new URL. The Python
  distribution has the same new name. Preserve the `dofus_touch_economy` import
  package, CLI commands, and `dofus_touch_economy_analytics` dbt project/profile
  identifiers for compatibility. Historical design/session records retain their
  original names; active repository links and clone instructions use the new name.
- The canonical local checkout is `Project/Games/dofus-economy-analytics`.
  The empty old root folder and obsolete Games junction have been removed;
  the project index and `Dofus Economy.lnk` point to the canonical folder.
  The installed screenshot catch-up skill symlink and private Git worktree links
  use the current location. Rebuild the root `.venv` when moving the checkout
  because console scripts and editable imports contain absolute paths.

- October 17 GitHub publication separates the screenshot catch-up workflow,
  private hosting preparation, daily crafting page, and Dofus game/server support
  into atomic commits on `origin/main`. The full local check passes 496 Python
  tests and all 126 dbt build/test nodes. Operational databases, imported game
  data, icons, credentials, and private verification reports remain ignored.
- October 19 publication groups the outstanding October 18 operational/session
  records, approved multi-user economies, and public homepage/Sign out changes into
  three atomic commits targeting `origin/main`. The complete local check passes
  515 Python tests and all 126 dbt build/test nodes. The account-isolation commit
  also passes 89 focused tests from an independent index snapshot before the
  homepage change. Private runtime configuration, databases, evidence, and reports
  remain ignored. GitHub publication does not perform the pending live-data cutover.

- The owner's modern Dofus / Tal Kasha professions are Hunter, Jeweller, and
  Shoemaker. Use those workspace-specific defaults for Today's Crafting Items
  and Profit Opportunities. Touch / Blair keeps Shoemaker, Jeweller, and Tailor.
  Explicit profession filters still win. All three PC professions already have
  source-backed recipes (including 47 Hunter recipes in the initial import), so
  this preference changes recommendation scope, not recipe ingredient definitions.

- The website now supports modern PC Dofus (excluding Retro) / Tal Kasha and
  Dofus Touch / Blair through linked header selectors. A year-long browser cookie
  remembers the choice; explicit tab URLs, hidden form values, and HTMX/fetch
  context pin reads and writes to that tab's workspace. Existing browser cart and
  checklist keys remain Blair's; PC uses separate keys. The public app label is
  Dofus Economy; the Python import package remains `dofus_touch_economy`.
- Game/server workspaces use separate SQLite databases with the same Alembic schema.
  Existing `DOFUS_APP_DATABASE_PATH` and the stored market string remain Blair's
  unchanged history; PC uses `DOFUS_PC_DATABASE_PATH` or adjacent
  `dofus_tal_kasha.sqlite3`, with market `Tal Kasha`. Request settings/session
  factories are selected without mutating shared app state. Existing Touch CLI
  commands and screenshot workflows continue to target Blair.
- `uv run dofus-sync-pc` initializes/migrates only the PC database and imports one
  pinned Dofusdude main-channel release, preserving source rows and official IDs.
  Same-name PC variants use `identity_category=dofus:<Ankama ID>` and remain
  distinct. Recipes resolve exact IDs and retain the source ingredient order.
  PC profession levels use explicit source-derived result levels up to 200;
  Touch retains its ingredient-slot rule. Legacy `touch_catalog_*` fields describe
  PC membership inside the separate PC database. Downloads/icons stay ignored.
- Initial PC import: Dofus 3 release 3.7.11.11, 13,469 items, 4,501 recipes,
  13,462 cached icons, seven missing icons, one rejected unnamed-category internal
  test item, and 242 out-of-scope recipes skipped. The optional
  `--benchmark-touch` seeded 700 unique exact-name/category Blair matches with
  `touch_blair_benchmark` provenance, original lot/time, and a source UUID note.
  These are explicitly labeled estimates, not observed Tal Kasha prices. No PC
  Sales history was fabricated, no Touch recipes were copied, and a read-only
  before/after digest confirmed every Blair table unchanged.
- Astrub exposes community Tal Kasha observations, but research found no documented
  bulk interface suitable for ingestion. No community prices were scraped.
  PC uses Dofusdude's versioned client-derived data rather than DofusDB's API;
  see `docs/game-server-workspaces.md` for source research and operational commands.
- BigQuery Sync has separate workspace controllers. Blair's targets stay unchanged;
  PC dataset names append `_dofus_tal_kasha` to each configured base dataset.
  No cloud provisioning/publication occurred. Existing hosted dbt remains Blair's
  configuration; PC needs separately provisioned targets and a separate dbt target.
  A PC snapshot dry run passed the unchanged schema contract.

- Public identity: analytics engineering for player-observed Dofus Touch item prices, crafting economics, sales behavior.
- The approved October 18 multi-user design is implemented and deployed against
  disposable VPS state as of October 19. See ADR 0005 and
  `notes/Multi-user Economy and Access Requests Design.md`. Google authentication
  is open to access applicants; the application checks approval on every request.
  The default Touch database centrally owns Google subject/email, approvals, and
  durable throttled notification state. The configured owner binds the reserved
  `owner` key on their first verified Google sign-in; other accounts start pending.
- October 19 entry-page preference: signed-out visits to the hosted `/` show a
  public homepage with an explicit **Sign in with Google** button. Valid gateway
  sessions at the same URL continue to the existing private Home checklist or
  account-approval screen. NPM's `/_dofus_session` auth subrequest is internal and
  cannot be called directly. Other operational paths/assets retain authentication
  and approval checks. Sign out sits at the far right of the app header, including
  on mobile, and at the right of the pending/denied page header. Its explicit
  `rd=/` clears the login session and returns to the public homepage.
- Alembic `0012` is now applied to both authoritative local databases after fresh
  online backups, rehearsals, a write lock, and exact before/after comparisons.
  Every prior field is unchanged; the 827 sold and 203 active Touch listings,
  capture records, and legacy price observations belong to the reserved owner.
  Integrity and foreign keys pass, and both local worlds render normally.
  Backups and verification: ignored
  `data/reports/vps-deployment-2026-10-18/local-ownership-applied.json`.
- Request SQLAlchemy sessions enforce an immutable owner scope across private ORM
  reads, aggregates, aliases, nested queries, relationships, and mutations. Legacy
  bulk mapping APIs and bulk inserts that bypass flush validation are rejected.
  The administrator has no other-user Sales bypass. Trusted local CLI/worker
  sessions default to `owner`; raw/Core connections remain maintenance-only.
- Catalogs, recipes, icons, and prices remain shared within each world. Contributors
  and the owner may invalidate their authorized observations; other contributors'
  free-text notes/reasons stay private. Listing/relisting and completed Sales append
  anonymous observations; an unchanged-price completion uses `sale_completed` and
  preserves the listing's linked original observation and Selling Since.
  Browser carts, selections, craft quantities, checklist, and world preferences
  are account-scoped; stale-tab writes are rejected and shared HTMX history is off.
  BigQuery web controls remain owner-only, with owner Sales and anonymous shared
  prices in snapshots, excluding identities, other-user Sales, and private notes.
- Invite mail uses private TLS SMTP configuration mounted only into the app.
  **SMTP is not configured yet**: the protected runtime file currently contains
  `{}`, so pending users truthfully see a saved request and pending notification.
  Only SMTP acceptance permits the sent message. Failed attempts retry at most
  once per ten minutes; the owner can retry from Access requests. Successful sends
  are not repeated on refresh. The Google OAuth Web credential cannot send mail.
  A private SMTP configuration path is still needed. The October 20 cutover
  verified that the owner has since signed in and has a bound Google subject.
- October 18 hosting progress: the owner supplied a valid Google OAuth Web
  client with the exact public callback. Its secret is installed only in private
  VPS configuration. The domain now routes through the Google login gateway;
  the signed-out homepage and branding pages remain public, other operational
  pages/assets redirect to Google, and
  unauthenticated APIs return 401. Nine unrelated proxy hosts are unchanged.
  NPM's actual internal peer changed to `.3` after restart; the private config uses
  the inspected current peer, not the older `.2` preparation value.
  At that checkpoint, the deployed app used disposable empty databases for both
  worlds and local SQLite remained authoritative. The October 20 Touch-only
  cutover above supersedes that state and verified owner sign-in. Remaining
  access-request work: configure SMTP, verify applicant sign-in and request delivery.
  A future PC cutover must stop local PC writers, back up local PC and current
  hosted state, inspect hosted PC for intervening writes, and transfer only the
  verified PC database and its icons. Preserve the production Touch database and
  its account registry; never overwrite them with the stale local Touch copy.
  Touch screenshot reconciliation now targets the VPS. Private progress and
  checks: `data/reports/vps-deployment-2026-10-18/status.json`.
- VPS deployment uses the existing Nginx Proxy Manager and a Docker Google OAuth2
  Proxy gateway, with Google identity headers overwritten by the gateway and
  application-managed account approval replacing the old gateway email allowlist. The app
  and gateway publish no ports; the gateway and separate public information service
  join the existing proxy network, while the app stays on its backend network.
  `DOFUS_PUBLIC_ORIGIN` enables exact HTTPS Origin/Referer checks for every write;
  the local `dofus-web` command remains loopback-only. Private records are scoped
  by account within the selected world's SQLite database.
- Runtime state belongs outside the VPS checkout, with app UID 10001 and login
  proxy UID 65532. OAuth secrets are mounted only into the gateway; SMTP configuration
  is mounted only into the app, and the private owner email stays in runtime config.
  Docker build inputs exclude operational data and
  secrets. The public-file policy also rejects deployment secrets and private keys;
  GitHub CI scans complete Git history with pinned Gitleaks.
- October 11 preparation passed the full local check (478 Python tests and 126 dbt
  build/test nodes), Git history/proposed-file secret scans, and isolated synthetic
  VPS container checks for migration, private networking, login redirects, cookie
  attributes, API and asset protection, forged credentials, origin denial, database
  integrity, and restart persistence. The actual Gmail callback and owner/other-user
  authorization still require real OAuth credentials and live testing.
- Historical October 11 preparation: live hosting/cutover was pending the hostname, owner Gmail address,
  and Google OAuth Web client configuration. No live database was transferred, no
  existing site was changed, and test containers/networks were removed. At cutover,
  choose the VPS as the single authoritative writer, stop local writers, transfer
  an integrity-checked online SQLite backup and separate icon cache, and resolve
  how local screenshot reconciliation and the optional Slack worker will access
  authoritative state. See `docs/vps-deployment.md`; private preparation reports
  stay under `data/reports/vps-preparation-2026-10-11/`.
- The user subsequently visited the proposed hostname and received NPM's default
  congratulations page. Read-only VPS inspection confirmed no deployed Dofus
  containers or production directories. This is pending deployment/routing, not an
  application error. Requested the owner Gmail and private OAuth Web-client file
  path; complete authenticated deployment before exposing operational state.
- The owner provided their Gmail address, saved only in ignored local configuration
  and the root-protected VPS secrets directory. The VPS now has an owner-only
  allowlist and a generated 32-byte session secret; live containers/routing/state
  remain pending. An existing local Google OAuth credential was inspected for type
  only and is a Desktop/installed client; it was not copied or used. A Web client
  with the selected hostname's exact `/oauth2/callback` URI is still required.
- Google branding required homepage/privacy links in the owner's actual console.
  Use the console's required fields rather than assuming Testing permits blanks.
  Public `/about`, `/privacy`, and `/public.css` pages now use a separate nonroot,
  read-only static container with no app network, database, or credentials. Exact
  NPM locations keep those pages public after the main upstream switches to login.
  The initial hostname points to the static service, so `/` shows information and
  operational routes return 404 until authenticated deployment is complete.
- Public information pages are deployed independently of SQLite cutover and OAuth
  credentials. NPM has a managed host, valid Let's Encrypt certificate, and Force
  SSL; the existing proxy-host records were preserved. Public HTTPS checks with a
  normal browser user agent pass through Cloudflare. Cloudflare's existing browser
  integrity check rejects default Python user agents with 1010; it was not changed.
  Public page files contain no personal email, server address, credential, or
  operational record. The policy refers privacy requests to the support address
  displayed by Google. Hosting/runtime details stay in private preparation reports.
- Session stopped at the owner's request before the next usage-limit reset. The
  VPS serves public branding pages only; local SQLite remains the authoritative
  writer, and the owner will continue recording sales locally. Do not use any
  earlier snapshot for eventual cutover: stop local writers and take a fresh
  integrity-checked online backup after OAuth/HTTPS access is ready. Resume with
  the Google OAuth Web-client file, complete owner-only login, then transfer the
  latest database and icons. Source was uncommitted at that stopping checkpoint;
  October 17 publication preserves the pending hosting/cutover state.
- The public README presents the current system as a local-first economy tracker and
  hosted analytics project. It states explicitly that FastAPI writes to SQLite and
  that BigQuery snapshots plus dbt builds are manual, separate publication steps.
- On October 4, the user considered making dbt outputs power the website reports
  but declined because immediate metric freshness is required. Keep Dashboard and
  operational reports on SQLite services; dbt remains the separate analytics path.
- The October 10 GitHub publication groups the prior session record, catch-up
  skill, ingredient ordering, and Sales chart updates into four atomic commits.
  The final full check passes 450 Python tests and all 126 dbt build/test nodes.
  Publication targets `origin/main`; operational files stay ignored. The local
  confirmation report is `data/reports/github-publication-2026-10-10/push-result.json`.
- Local stack: Python 3.12, uv, FastAPI, Jinja, vendored HTMX, SQLAlchemy, Alembic, SQLite, dbt Core, dbt-duckdb, and DuckDB.
- Implemented application: a loopback-only FastAPI/Jinja/vendored-HTMX website with versioned JSON endpoints. SQLite owns operational state while DuckDB and dbt remain the downstream analytical layer.
- Application prices are append-only observations with audit-preserving invalidation. Item Search records total price with implicit quantity one; each new `item_cost.csv` checksum now seeds idempotent, lot-one current-price observations, using the last file occurrence for duplicate identities without creating Sales listings.
- The repository dbt graph consumes the latest fully manifested operational snapshot:
  nine staging models, four intermediate models, and five marts. Current recipe
  economics are modeled per crafted item and observed market with explicit ingredient
  resolution and price coverage; incomplete costs, profit, and ROI remain null.
  Generic and singular tests enforce identifiers, relationships, amounts, grains,
  cost arithmetic, completeness rules, and profit and ROI definitions.
- BigQuery stores governed ratio results as `NUMERIC` with nine fractional digits.
  Cross-adapter dbt assertions must compare ratios with the same dispatched division
  formula rather than multiplying a rounded ratio by a large denominator and applying
  a fixed absolute tolerance.
- Raw CSVs, SQLite and DuckDB databases, import reports, secrets, task-observer files, and worktrees stay local and ignored.
- Canonical local sources: `item_sales.csv`, `item_recipes.csv`, and `item_cost.csv` under `data/raw`.
- Only synthetic samples may be committed until redistribution rights are established.
- Current CSV abbreviated dates mean ingestion and date-dependent models require deterministic ISO dates from a re-export or an explicitly approved parsing rule; never infer missing years.
- Source-derived costs, profits, differences, and ROI are preserved for reconciliation but recomputed as governed measures.
- `item_cost.csv` and `item_recipes.csv` are included in the application importer; `item_sales.csv` remains deferred until its dates and grain are deterministic.
- Item identity uses whitespace-collapsed Unicode case-folded exact names. Cost identities also include normalized category; ambiguous recipe ingredients remain unresolved rather than being guessed.
- A no-result search offers advisory close-name links and manual item creation. Similarity never establishes identity, exact duplicates are blocked, and each item records whether it was first created by import or manually.
- Manual item names and entered category overrides are whitespace-normalized and title-cased at the start of each space-delimited word; apostrophes and other punctuation do not start a new capitalized word. When category is omitted, a reviewed final-word equipment suffix may infer it; explicit category input wins and arbitrary substrings never classify an item.
- The shared page header exposes Home, Item, Sales, and Data as top-level navigation. Data contains BigQuery Sync, Dashboard, and Insights, with the Data tab active on any of those pages. Item, Sales, and Data open click- and keyboard-controlled submenus whose links are alphabetized; the Sales activity destination is labeled Activity in the submenu and Sales Activity in the page title and H1. Only one submenu can remain open; opening the other closes it, and pointer or keyboard focus outside the menus plus Escape closes the active submenu. Incidental hover does not expose another menu. The active destination remains identified inside its submenu. A blank item query renders the full catalog in 100-row pages; typing filters it by normalized name, and the checkbox-style Category dropdown accepts multiple exact categories combined with OR while combining the category group with the name query using AND. Repeated category query parameters persist through HTMX searches, sorting, and pagination. Multi-value option panels open as compact, bounded overlays instead of expanding the form grid or inheriting full-size text-input geometry. Item Search headers sort by name, category, weight, current price, or observation date in either direction, with inactive headers starting descending, active filters preserved, and missing values kept last.
- Item icons are cached locally by UUID and shown in Item Search, item detail, recipes, and Sales. Fetching prefers the current Dofus Touch client data, then exact DofusDB and Dofus Wiki matches; reviewed legacy-name aliases cover outdated source spellings without fuzzy identity matching. The live catalog sync imports every unique exchangeable Dofus Touch item/category identity without deleting local rows or replacing existing UUIDs, prices, provenance, or history. It maps the official nonnegative integer `realWeight` field to nullable item weight in pods; zero remains valid, while unmatched or invalid weight remains null. It also corrects exact matched display-name casing and fills a missing display category when one unique exact official Dofus Touch identity exists. Existing catch-all `Resource` categories refine to a more specific exact current type, with unanimous exact DofusDB legacy matches as fallback; legacy `Cape` display categories refine to the current official `Cloak` type. Missing or conflicting matches remain unchanged. The original `identity_category` and source records stay unchanged so imports retain stable identity and raw provenance.
- Every successful live catalog sync checks every local normalized name against all names in Ankama's current English Dofus Touch Items payload, including non-exchangeable items; reviewed legacy-name aliases count as their current official name. Nullable `touch_catalog_status`, check time, and exclusion reason persist the authoritative result. Verified and not-yet-checked items remain active; excluded items are hidden from search, detail, recipe/calculator, price, Sales, and icon-target surfaces, and recipes with any excluded resolved ingredient are hidden. Manual recreation of an excluded name is rejected, but source rows, recipes, observations, listings, and analytical snapshots retain the item for audit. The 2026-08-23 reconciliation checked all 11,400 local rows: 10,948 verified and 452 excluded. `Chouquish Belt` was corrected to official casing, and Violet Arrow Helmet plus Violet Arrow Cape are excluded.
- The ignored `data/app/item_icons/` cache is independent of SQLite. Copying or
  restoring the database does not restore its files; run `uv run dofus-fetch-icons`
  when the cache is absent. On 2026-08-22, the canonical cache was rebuilt with
  11,390 available PNGs (93 MB); ten upstream images remained unavailable.
- Live Dofus Touch recipes sync from Ankama's English client data as a checksum-idempotent, append-only provenance batch. Only exchangeable recipe results are in website scope; every crafted item and ingredient must resolve to the local catalog before any rows are written. A newer source checksum appends a new recipe version, so prior CSV recipes and price or Sales history remain intact while item detail selects the latest recipe. Recipe ingredient names link directly to item detail and show their current per-unit price and quantity-adjusted total cost; missing market observations remain explicit rather than using static client prices. Resolved per-unit prices are inline-editable on Enter or blur; each edit appends only the ingredient's price history and reloads the recalculated recipe without creating a Sales listing. Ingredient rows show calendar-day age and exactly one of Missing price, Stale price, or Current price; a price is stale at seven days and a same-day edit is age zero. Item detail also shows the standard required profession level derived from ingredient-slot unlocks: one or two ingredients require level 1, then three through eight require 10, 20, 40, 60, 80, and 100. The source `resultLevel` remains raw provenance and is not mislabeled as a profession requirement.
- The Recipes page uses a page-specific 100rem-wide content shell so more of its table remains visible on desktop while small screens retain horizontal overflow. It lists the latest recipe per crafted item and derives current item price, recipe cost, profit, and ROI in bulk through a scalar projection, then renders at most 100 rows per page. Each row also shows the count of active Sales listings for that crafted item; the count links to the matching Currently Selling filter and is sortable. Its URL-backed filters combine item-name substring, checkbox-style multi-select exact categories, checkbox-style multi-select exact professions, a single dual-handle standard profession-level range with synchronized numeric endpoints, and profitable/non-profitable/unknown economics. Categories combine with OR, professions combine with OR, and distinct filter groups combine with AND; repeated query parameters persist through sorting, pagination, and price updates. Numeric typing updates only its corresponding hidden range and visual track; it never writes the peer numeric endpoint. On commit, an out-of-order value is constrained back to the peer rather than moving the peer, while direct range-handle dragging retains synchronized endpoints. Every displayed column sorts in either direction with missing values last, and rows link to the item's recipe section. Each Current Price cell is inline-editable on Enter or blur; a save appends a quantity-one price observation without creating a Sales listing, recalculates recipe economics, preserves filters, sorting, and page, and restores the prior scroll offset when possible. Row-level Add controls persist selected item UUIDs and quantities in a browser-local Recipe Calculator cart.
- The Recipe Calculator accepts up to 100 latest-recipe items with craft quantities from 1 through 1,000. Every craft name in Select Craftable Items links to that item's detail page, including both server-rendered selections and rows restored or added dynamically in the browser, and the selection table exposes sortable Cost Per Item derived from current ingredient prices. New entries default by current recipe cost: below 50,000 kamas uses five, 50,000 through below 100,000 uses four, 100,000 through below 250,000 uses three, 250,000 through 500,000 uses two, and above 500,000 or incomplete cost uses one. Out of Stock retains its separate sales-velocity Suggested Restock measure but uses these cost tiers when adding to Recipe Calculator. Existing browser-local quantities and explicit entry-point overrides remain unchanged. The Combined Shopping List has one row per unique craftable-item/ingredient pair: repeated slots for the same ingredient within one recipe are consolidated, while an ingredient shared by multiple crafts is split into each craft's attributable quantity. Each row shows both its craft-attributable quantity and the canonical ingredient quantity across every selected craft. Overall cost and weight still sum every craft requirement, while Unique Ingredients and cost completeness remain identity-based rather than counting split rows twice. Its summary omits the redundant Total Crafts and Price Coverage cards, while Total Weight remains complete only when every ingredient weight is known and Known Weight remains explicit otherwise. Cart membership, craft quantity, and calculation selection persist separately in browser-local storage while remaining non-authoritative request state. Row checkboxes plus Select all and Select none control the next calculation; unchecked items remain in the cart until explicitly removed, while the toolbar reports only the checked selection count rather than repeating cart size. Shared cart-entry pages reread browser-local cart membership and calculation selection when restored from the back/forward cache, so an item explicitly removed in the calculator returns to Add after Back navigation. Resolved shopping-list unit prices are inline-editable on Enter or blur; each save appends a quantity-one price observation, saves and restores the Combined Shopping List sort column, direction, and scroll offset for the recalculated page, resubmits the current calculator selection, and recalculates every affected total without creating a Sales listing. Selling is available only after calculation in the open Selected craft breakdown, which contains an independent Sell checkbox and whole-kama Sale Price Each prefilled from a whole current unit price when available. The explicit bulk action atomically creates one active listing and linked price observation per Craft Quantity for every checked item, uses one shared start time, disables and guards the form after its first submission, and then opens Currently Selling with the actual listing count. Only after that successful redirect, each checked craft is removed from browser-local cart membership and calculation selection; failed validation keeps the cart intact, and cached Back navigation reloads stale calculator results. Any invalid selected price or quantity writes none of the batch. Unresolved ingredients and missing prices remain explicit.
- Ingredients to Buy in the Combined Shopping List places sortable `Profession`
  first, image-linked `Craftable Item` second, and `Ingredient` third. Rows default
  to profession ascending, craft name ascending, and original recipe ingredient
  position within each craft, matching the item page. Profession exposes the active
  ascending sort. Reordering the columns advances the browser sort key to v3,
  invalidating prior index-based state once; price recalculations preserve sorting
  against the new column order. Sort restoration compares the saved
  direction with the server-provided active direction before toggling, so the
  default profession order is not accidentally reversed during a price reload.
  Clicking Profession or Craftable Item after sorting another column restores
  the original group/recipe order as the tie-breaker, including when names sort
  descending; it never inherits ingredient order from the previous column sort.
  Split rows for the same market ingredient use unique input identifiers while
  retaining the shared append-only price update.
- In-game recipe display is authoritative for Combined Shopping List ingredient
  order. The current Touch client's `RecipeBox.setupRecipe` appends slots in the
  source `ingredientIds` order; it applies no separate ingredient sort. Those
  arrays can change order even when ingredients, quantities, and professions do
  not change. The October 5 refresh appended 3,292 order-only recipe versions from
  user-cached production data; all 4,109 source-backed latest recipes now match the
  game's order. Ancestral Ring starts Scratchy Wool, Purple Warko Hairs, Podgy Tofu
  Leg, Tourmaline, Dragomilk, then Ancestral Treechnid Essence. The 68 legacy
  recipes without a current source remain intact. No application sort change or
  item-specific exception was needed. Original recipes/provenance, prices, and
  Sales rows are unchanged. The ignored audit is
  `data/reports/touch-recipe-order-refresh-2026-10-05.json`; it records the verified
  backup, evidence hashes, appended version IDs, and saved-state checks.
- Once at least two items are present in the Recipe Calculator craft cart, Suggested Similar Crafts recommends up to ten current recipes that are not already in the cart and share at least one exact ingredient. Matching uses canonical item identity for resolved ingredients and normalized source names for unresolved ingredients. Results rank by the percentage of the candidate recipe covered by the cart's combined ingredient set, then shared ingredient count and the number of cart recipes overlapped. Each compact row shows item, profession and level, shared-ingredient measures, current-listing count, completed-sale count, and Add. Recommendations refresh after cart additions, removals, and browser-local cart restoration, regardless of the rows' calculation-checkbox state.
- The Selected craft breakdown sales form opts out of the shared two-column form grid so its instructions, full-width table, and Add Checked to Sales action remain vertically stacked. Its rows default to Profession ascending, then Category ascending, then craft name ascending, and the Profession header exposes that primary active sort state. Its Sell header checkbox selects or clears every craft listing checkbox and reflects partial row selection with an indeterminate state. Its table retains horizontal overflow only when the viewport is narrower than the table's content requirement.
- Every Selected craft breakdown row shows the crafted item's catalog Category directly after Profession, with missing categories labeled Uncategorized, an editable 1-through-1,000 Quantity, and sortable Total Estimated Profit as Sale Price Each multiplied by Quantity minus Total Recipe Cost. Quantity edits synchronize the browser-local calculator cart and the primary selection input; row cost/profit plus the breakdown KPI strip update immediately. Recalculate Shopping List submits the synchronized primary calculator form so ingredient quantities, weights, and costs refresh consistently, while Enter in a valid Quantity triggers the same action. The KPI strip combines every displayed craft into Total Craft Quantity, Total Recipe Cost, Projected Sales, and Total Estimated Profit; Sale Price Each edits update projected sales and profit immediately, and any missing or invalid input needed for a total makes that KPI explicitly Incomplete. The initial row profit uses the whole current-price default, and a missing or invalid sale price or incomplete recipe cost remains an explicit em dash.
- Every primary page and item detail begins with a concise purpose statement beneath its H1; market context and item metadata remain separate factual lines.
- Every data-bearing web table supports sorting on its primary displayed data columns. Paginated Item Search, Recipes, Currently Selling, and Sold History remain server-sorted; item recipe/history, Sales daily totals, Profit Opportunities, Best Sellers, Out of Stock, and Recipe Calculator tables use the shared typed client sorter. Selection, calculator, Action, and accessible per-row secondary-detail disclosures are intentionally not sortable.
- Catalog rows show title-cased category labels, latest valid total price without a currency suffix, and date-only observation time for the active market. Prices are selected in one bulk window query, and every row cell opens item detail for append-only price entry rather than direct mutation.
- Item detail presents one inline Current Price field that saves on Enter or blur and appends price history without creating a Sales listing. Visible history is a Date Observed/Price/Action table that keeps only the newest valid row for each unique UTC observed-day and total-price pair while retaining every underlying observation for audit; its confirmed X action atomically audit-invalidates every valid observation in the displayed item/market/UTC-day/total-price group, including duplicates outside the history limit. This removes the visible row and restores the previous valid Current Price when necessary without physically deleting financial history or overwriting earlier invalidation records. Single-observation API invalidation retains its original scope. The Recipe heading places the crafted item's Category between Profession and Required Level, and its explicitly labeled Add to Recipe Calculator action uses the shared browser-local cart. A nonpersistent Craft Quantity preview scales every recipe ingredient quantity, row total cost, and the total recipe cost from 1 through 1,000 without changing stored recipe or price state. Craft Quantity, cart status and action, and Open Recipe Calculator share one responsive control row. The quantity survives an ingredient-price save and redirect through one-use per-tab browser state, then is discarded so it never becomes durable recipe or cart state. Classic scripts co-loaded on item detail use script-specific top-level identifiers so browser lexical declarations cannot collide and prevent the cart handler from binding. Crafting Metrics use responsive Recipe Cost, Profit, and percentage ROI cards, with an explicit incomplete-cost state when ingredient prices are missing.
- Each Sales row represents one item listing with an editable asking price, `selling_started_at`, and nullable `date_sold`; lot quantity is implicit and not part of the Sales workflow. New Sales entries require a positive price, and active price fields save on Enter or blur without a separate Update button. Entering or editing a Sales price appends a linked quantity-one price observation and makes it the item's current price while preserving history; Duplicate alone does not add redundant price history. Only explicit Sales actions create listings; item-page, recipe, and API price observations never enter Currently Selling. Sales → Activity starts with Add item for sale. It searches the catalog on demand, accepts 1–1,000 copies at a price per copy in thousands of kamas, and creates one individually sellable listing and linked price observation per copy. This entry path is independent of the Recipe Calculator cart. Currently Selling derives read-only Cost from the latest recipe and current ingredient prices and derives estimated Profit as row price minus that cost. Marking sold atomically stores `date_sold` plus a nullable `recipe_cost_at_sale` using the recipe and ingredient observations available at that timestamp. Sold History derives fixed realized Profit as its recorded asking price minus that stored cost; later ingredient prices do not alter it. Legacy sold rows without a snapshot reconstruct cost only from known recipe structure and ingredient observations recorded no later than the sale timestamp, otherwise Cost at Sale and Profit at Sale remain missing. The Sold History return action clears both `date_sold` and the cost snapshot so the restored active row resumes current estimates. Active and sold cost/profit remain sortable and filterable. The Currently Selling summary displays both active count and summed asking price. Currently Selling preserves the original Selling Since date and derives a sortable nullable Relisted Date from the listing's latest linked price observation when that observation occurred after listing creation. Manual repricing and Apply suggestion share this append-only relist behavior. A manual price-review suggestion appears only after at least fourteen Pacific calendar days from the latest relist, or from Selling Since when the listing has never been repriced; the lower of a 5% markdown or the item's all-time completed-sale median is shown with its basis and completed-sale count. Applying an adjustment resets that review clock, and a later prompt labels age as days since relist. No price changes automatically; Apply suggestion preserves the current Sales view and scroll position. Duplicate/mark-sold actions use accessible icons. Currently Selling row actions save and restore the exact scroll offset across their full-page refresh, with a section anchor as the no-storage fallback. Row checkboxes and a select-all control support atomic bulk Mark sold and Delete actions; bulk deletion requires confirmation, and a stale selection cannot partially mutate the batch. Active and sold tables each render 50 rows per page. Filters and cost/profit sorting precede pagination, counts and totals cover all matching rows, and the chart remains independent of table filters. Bulk selection applies only to the visible page. Mutations preserve page state; sorting resets only its own table page, and filter submissions reset both. Active and sold tables sort independently by any displayed data field; inactive headers start descending, actions preserve both sort selections, and sort links return to the originating section anchor. The collapsible **Search listings and past sales** panel precedes the activity summaries and combines normalized item-name substring, exact category, active/sold status, inclusive asking-price and computed-profit ranges, and inclusive activity-date ranges. Activity dates use `selling_started_at` for active rows and `date_sold` for sold rows in `America/Los_Angeles`; filters remain in URLs, sort links, and mutation redirects. Sales dates and chart totals are displayed and grouped in the same timezone. Sales Over Time ignores the table filters and always shows three completed-sale series: All Sales, All Cost, and All Profit. All Cost and All Profit include only completed Sales with known Cost at Sale; missing cost is never treated as zero. Stored timestamps remain UTC. Read-only prices use comma grouping. Craftable-item price entries use thousands of kamas with explicit unit labels; ingredient Per Unit Price and non-craftable catalog items use literal full kamas. Page sections are title-cased and collapsible. Row deletion requires browser confirmation and does not delete linked price history.
- Out of Stock Items groups completed Sales by catalog item and includes an item only when it has at least one sold listing and zero active listings. Each row shows category, sold count, a sortable Suggested Restock quantity, latest Pacific sale date and price, current price, current recipe cost, profit and ROI at the last sale price, and a shared Recipe Calculator cart action for craftable items. ROI is profit at the last sale price divided by current recipe cost and remains missing when profit or a nonzero recipe cost is unavailable. The default order is Profit at Last Sale Price descending with missing profit last. Suggested Restock averages each item's elapsed sales-active days from listing to sale, where a sales-active day is a distinct Pacific calendar date with at least one registered completed sale anywhere in the application. It suggests three items at an average of at most one active day, two above one through five active days, and one above five; calendar gaps with no registered sales do not slow the recommendation. Adding a craftable Restock Candidate to Recipe Calculator seeds its browser-local Craft Quantity with Suggested Restock instead of the shared cost-banded default, and an item already in the cart keeps its existing quantity until acted on. On Restock Candidates only, the `Added ✓` control remains enabled and clicking it removes the item from both cart membership and calculator selection before restoring `Add`; other shared cart surfaces retain their disabled added state. Its table restores normal cell padding because its read-only values do not use Item Search's full-cell links; this keeps Sold Count and Last Sold visually separate. Marking the last active listing sold makes the item eligible; adding or reopening any active listing removes it from the projection.
- Profit Opportunities evaluates every latest recipe with a complete current crafted-item price and complete current ingredient prices; completed Sales history does not limit eligibility. It includes only positive current profit, shows at most the top 100, and ranks Improving recipes first, Newly Priced recipes second, and other Profitable Now recipes third. The prior baseline holds the current crafted-item price constant and uses each ingredient's immediately previous valid observation, so ROI change isolates ingredient-cost movement. Improving requires positive ROI change; Newly Priced means the prior recipe cost was incomplete. Every row has visible sortable Profession, Profession Level, and Currently Selling columns. Its URL-backed multi-profession filter defaults to Shoemaker, Jeweller, and Tailor; an explicitly empty selection means all professions. Its maximum profession-level filter defaults to 60 and accepts standard levels through 100. The zero-active-listing filter is enabled by default but can be explicitly cleared; availability, profession, and level filters are applied before summary counts and the 100-row limit. Primary decision measures remain sortable, secondary economics plus completed sale count live in accessible click/keyboard row details, and every row can be added to Recipe Calculator.
- Best Sellers groups every catalog item with completed Sales history and defaults to sold-count ranking with recorded revenue as the tie-breaker. It reports average recorded sale price, average elapsed listing-to-sale days, latest Pacific sale date, active listing count, current price, current recipe cost, total known completed-sale profit, and estimated current ROI. Total Profit sums completed Sales whose stored Cost at Sale or historically reconstructed cost makes realized profit known. The summary's Top Profit ranks that aggregate and orders Most Units Sold, Top Profit, and Top Revenue beside one another. Historical metrics come only from completed listings; current ROI remains an estimate using the latest valid market and ingredient prices. Its Sales Performance table keeps Sold Count and the sortable Currently Selling count among the primary visible decision columns within a 64rem minimum width, while lesser metrics remain in accessible click/keyboard More disclosures instead of requiring a 105rem horizontal table. Craftable rows share the browser-local Recipe Calculator action.
- Data > Dashboard uses known realized profit from completed Sales as its North
  Star. The default 30-day window and 7-/90-day controls end on today's Pacific
  date, compare with the preceding equal-length period, and explicitly include a
  partial today. The page provides daily profit and revenue lines, sales-volume
  bars, revenue/count/margin/time-to-sell KPIs, cost coverage, the all-date active
  inventory value/count and price-review count, and the five highest known-profit
  items in the selected period. Profit and margin use only sales with known costs;
  unknown profit remains missing, no-sale days are zero, future timestamps are
  excluded, and stale history does not shift the reporting window. Native SVG
  points support pointer, touch, and keyboard readouts; a sortable daily table
  supplies exact values. Calculations stay in the Sales-backed dashboard service
  with no request-time warehouse writes or external chart dependencies.
- Insights is a read-only stakeholder report that synthesizes the existing governed Sales and recipe services. Its executive KPIs, analyst readout, action queue, and category table cover completed-sales volume and revenue, average time to sell, active listed value, historical known profit, seven-Pacific-calendar-day momentum versus the prior seven days anchored on the latest recorded sale, repeat demand, revenue concentration, cost coverage, overdue price reviews, out-of-stock items, and complete current crafting opportunities. Category reporting case-folds labels and rolls `Cape` plus the official cosmetic `Ceremonial Cape` category into the broader `Cloak` family without changing catalog identity. Category Performance includes a sortable Profession column derived from the latest recipes of sold items; multiple distinct professions are alphabetized and comma-separated, while categories without a craftable sold item show an em dash. Missing prices or costs remain explicit, and the page makes no request-time DuckDB, BigQuery, or dbt calls.
- Bulk-toolbar text buttons explicitly override compact row-icon geometry so Mark
  selected sold and Delete selected share the same height, padding, line height, and
  alignment without enlarging row-level delete buttons.
- Item detail shows item-scoped Currently Selling and Sold counts derived from
  normalized application `sale_listings`. Counts are always visible, including zero,
  exclude listings for other catalog items, and link to the matching item/status
  filter on the Sales page.
- For small application iterations, avoid broad README/design-document edits unless a public contract changes or the user asks; still maintain the required `MEMORY.md` and dated session note at session end.
- Sales Activity inline price edits offer an explicit Yes/No dialog when other
  active listings share the exact item UUID. The prompt names the item and counts
  all other active listings, including those hidden by filters or pagination. Yes
  reprices every active listing for that item in one transaction; No or Escape
  saves only the edited listing. Each updated listing receives a new quantity-one
  observation at the shared relist timestamp; prior observations, listing start
  dates, sold history, and same-name items with different identities are preserved.
  Sort/filter state and scroll restoration continue through the existing redirect.
- Activity performance phase one was authorized and implemented on 2026-09-05:
  bounded HTMX item search, independent 50-row table pages, one materialization of
  completed Sales per request, current ingredient-price queries restricted to the
  requested items, and latest-only current recipe loading. Historical recipe-cost
  reconstruction remains unchanged. Local Chromium warm loads fell from about
  2 seconds to 0.44–0.52 seconds; decoded HTML fell from 5.94 MB to 0.43 MB and
  elements from 28,665 to 3,139. These are local samples with a changing live
  dataset, not production percentiles. A disposable 7,660-row history kept HTML
  bounded but took 0.79–0.83 seconds for warm server GETs because calculations and
  Python filtering/sorting still process full history. Partial updates, historical
  projection changes, and native-WSL storage remain follow-on options. See
  `notes/Sales Activity Performance Research and Proposal 2026-09-05.md`.
- When a manual `uv run dofus-web` launch reports port 8000 in use, inspect the
  listener before changing anything. An agent-started background app may still
  own the port; stop that identified instance when handing control back to the
  user's terminal, then verify the loopback address can bind.
- A later cost import may enrich a sole uncategorized manual item with its category while preserving the stable UUID, manual creation provenance, recipes, and price observations.
- The application importer validates both file contracts before writes, is idempotent by dataset checksum, preserves accepted and rejected raw-row provenance locally, and reports how many unique cost prices were seeded.
- Additive SQLite migrations for referenced tables should use supported direct `ALTER TABLE` operations rather than batch table rebuilds while foreign-key enforcement is active; populated upgrade tests must include dependent rows.
- Operational schema, Alembic migration, import CLI, repositories and services, HTML/HTMX interface, JSON API, local security boundary, and documentation are complete on `feature/fastapi-price-tracking`.
- A repository-owned loader now extracts eight exact-schema operational SQLite
  tables in one read-only transaction and publishes content-addressed, partitioned,
  clustered raw snapshots to both BigQuery base datasets. The manifest is appended
  last so dbt cannot select an interrupted partial upload; reruns are idempotent by
  SHA-256 content hash. The loader uses user Application Default Credentials and
  never writes source rows to tracked intermediate files.
- Existing BigQuery raw tables may be evolved only by appending new nullable
  contract columns. Unexpected columns, required additions, type changes, and mode
  changes still stop the loader for explicit review.
- The ambiguous `item_sales.csv` still requires deterministic dates and confirmed
  row grain. Hosted Sales analytics instead use normalized application
  `sale_listings`, whose stable IDs and timestamps satisfy the operational contract.
- Local DuckDB remains the dbt Core profile and now runs the full model and data-test
  graph against nine small synthetic operational seeds. The seeds are enabled only
  for DuckDB, cover two markets plus complete, missing-price, unresolved, and
  invalidated-price cases, and never substitute for private BigQuery snapshots.
- Hosted pilot: use a free single-user dbt Developer project with BigQuery while
  retaining dbt Core and DuckDB locally until model parity is demonstrated.
- Hosted pilot environments use `dofus_dev` and `dofus_prod` base datasets in a
  dedicated Google Cloud project, dbt's Core `Latest` runtime, and a 1 GB
  maximum-bytes-billed guardrail.
- The free dbt Developer plan requires service-account JSON authentication for
  BigQuery. Credential files never enter Git; `.secrets/` is ignored and rejected by
  the public-file policy.
- Hosted data remains limited to synthetic sources or normalized private SQLite
  state published through the contracted snapshot loader. Never upload private CSVs
  manually.
- Account-side BigQuery and dbt connection, GitHub, development, and production
  environment setup is complete. Snapshot
  `afc1d6b429721529f3468ae8f395f0541cc817c71f54e75537a58512af3113ea`
  is verified in both US base datasets with 67,266 normalized rows each. Guarded
  development and production BigQuery dbt builds each passed all 96 model and test
  nodes. Both marts datasets contain 11,400 items, 1,138 price observations, 181
  Sales listings, and 18,943 latest-recipe ingredient rows. No scheduled deployment
  job exists. Those cloud results predate the local recipe-economics models; no
  BigQuery publication or hosted build was run for the 2026-08-29 dbt work.
- Google Cloud CLI 581.0.0 is installed outside the repository under the WSL user
  directory, and user ADC is configured with `claude-projects-489306` as its quota
  project. ADC remains outside Git and can be revoked separately from dbt Cloud's
  service-account key.
- The loopback BigQuery Sync page manually runs the fixed content-addressed snapshot loader against configured project `claude-projects-489306`, location `US`, and datasets `dofus_dev` plus `dofus_prod`. A process-local manager rejects overlapping runs and retains the latest capped, timestamped progress log; the browser cannot supply commands, targets, or credentials. Table-level progress never includes source rows. A successful run updates raw snapshots only, so dbt Cloud builds remain separate manual actions.
- Sales Over Time remains independent of the active table filters. Listed includes
  every active or completed listing's recorded Sales Price grouped by its Pacific
  `selling_started_at` date. All Sales, All Cost, and All Profit remain grouped by
  Pacific date sold; cost and profit exclude completed Sales with unknown Cost at
  Sale rather than treating missing cost as zero. The KPI strip, checked series
  controls, four-line chart, and daily table expose the same measures. Listed, All
  Sales, All Cost, and All Profit begin visible; each control hides its matching line
  and points immediately, while the final visible series cannot be unchecked.
- Sales Over Time defaults to the last seven Pacific calendar days including
  today. Its URL-backed `chart_range` choices are 7, 14, 30, 60, 90, and historical.
  The selected period filters the chart, Total summary, and Daily Totals; finite
  windows include every calendar date in the range and exclude future dates.
  Historical retains the full recorded activity history. Range links preserve
  table filters/sorting/pages, and filtering, clearing filters, sorting, pagination,
  and sale mutations retain the chosen range. Empty periods keep the range choices
  visible. Today cards retain their existing current-day/inventory definitions.
- The Listed chart line breaks across days without priced listing activity,
  including historical calendar gaps with no daily record. Consecutive listing
  days connect; isolated days keep only their point. Totals and the other series'
  existing connection rules are preserved.
- Sales Over Time summary cards use exactly two four-column rows: Total Listed,
  Total Sales, Total Cost, and Total Profit above Listed Today, Sold Today, Cost
  Today, and Profit Today. The user explicitly requested the lower Listed metric
  to sum asking prices across all currently active listings, regardless of listing
  date, then requested the Today labels. The explanatory note states that Listed
  Today is the active inventory total; the other three cards show today's Pacific
  sales activity. Both rows ignore table filters. Days without sales show zero in
  the three daily cards; completed sales with no known cost retain
  missing cost/profit indicators. Small screens scroll each four-card row
  horizontally instead of stacking. The scoped grid rule overrides the shared
  mobile metric layout; the stylesheet URL is versioned to refresh cached styles.
- Sales Over Time points show an immediate tooltip on pointer hover, keyboard
  focus, or tap, containing series, date, amount in kamas, and included
  item count. Date, the selected series amount, and Count occupy separate tooltip
  rows; Cost/Profit also have a known-cost Coverage row. Points expose
  accessible labels and focus outlines; pointer exit, blur, Escape, and series
  toggles dismiss the tooltip. Its fixed, theme-aware placement stays within the
  viewport, including narrow screens. Native SVG titles remain as a fallback.
- Sales page labels, notes, chart axis, and tooltips omit Pacific Time wording at
  the user's request. Underlying date grouping and period boundaries continue to
  use `America/Los_Angeles`.
- Correct accidental duplicate active listings by backing up the operational
  database and deleting only the duplicate active rows. Do not mark data-entry
  duplicates as sold because that would corrupt sales history and analytics.
- The Recipes catalog has an opt-in `not_currently_selling` filter labeled "Show
  only items not currently selling." It keeps recipe outputs with zero active sale
  listings and is preserved across recipe sorting, paging, and inline price updates.
- For screenshot-based Sales reconciliation, keep screenshots outside the tracked
  repository, remove only visually confirmed screenshot overlap, and classify a
  sale as in-scope only when the item's latest recipe has an explicitly approved
  profession. Require exact item-name identity and enough active listings for every
  occurrence. For `sold`, reserve oldest exact-price matches first, then assign the
  oldest remaining exact-item listing and correct its Sales Price to the screenshot
  price. Back up SQLite before mutation and write the confirmed batch atomically with
  recipe-cost snapshots calculated at the assigned sale timestamps. Never fabricate
  missing listings or guessed item identity.
- The reusable repository skill is
  `.agents/skills/dofus-sales-catch-up/SKILL.md`, callable as
  `$dofus-sales-catch-up`. By default it reads today's owner image uploads in
  Duchess Nikki's Slack `#dofus-touch`, using Pacific date boundaries and exact
  message timestamps. Explicit supplied images, Downloads, or dates override this.
  Per-attachment provider IDs and SHA-256 hashes in committed private audits or
  capture records prevent replay, including reuploads and multiple same-day runs.
  A timestamp cutoff alone must not hide unresolved uploads or new attachments
  on older messages. Existing October 12 audit fields already support this lookup.
  Same-day subsequent reports use `manual` at their message timestamps and bypass
  the next-day allocation helper; each run keeps a unique timestamped private audit.
  Slack originals stay available; the installed skill symlink shares these changes.
  It also reconciles supplied screenshot batches and allocates
  missed reporting days by observed weekday sale-count means. Its deterministic
  helper plans whole-sale allocations with largest remainders, preserves actual
  prices/revenue, and rejects invalid listing/evidence time bounds. It never writes
  SQLite; the existing capture planner and Sales service own matching and writes.
  The user skill directory also links to this repository skill for discovery.
  Use documented reporting checkpoints rather than `MAX(date_sold)` to establish
  screenshot coverage. Keep imputed dates out of future training and preserve
  the established complete August 22–September 12 baseline unless independently
  verified daily observations justify extending it. Zero-sale exposure requires
  a documented complete check; missing reports are not zero-sale days.
- The owner authorized automatic deletion of processed screenshot originals from
  Downloads. The catch-up skill now requires a byte-identical, SHA-256-verified
  private evidence copy and a completed, verified sales audit before removing only
  the used originals. Recheck hashes before deletion, retain blocked/uncertain or
  modified originals, and record cleanup. Retry failed cleanup without replaying
  committed sales. The installed user-directory symlink shares this updated skill.
- On October 11, `IMG_9542.png` committed nine exact active equipment sales totaling
  383,000 kamas on the single October 11 reporting day at the screenshot save time.
  All use `manual`, with no price corrections or unknown historical costs. Eleven
  resource-lot notifications remain out of scope and unchanged. The private audit
  is `data/reports/manual-screenshot-sales-2026-10-11.json`; do not replay it.
  An integrity-checked backup and isolated rehearsal preceded the atomic update.
  Verification proves exactly nine listings changed, no observations appended,
  original starts and unrelated data preserved, and counts of 786 sold/215 active.
  The original screenshot was deleted from Downloads after successful saved-state
  verification; its verified copy remains in the ignored audit evidence directory.
- On October 18, reconciled the two October 17 Slack screenshots for Touch / Blair:
  26 existing equipment listings sold for 1,455,000 kamas, with no price corrections
  and all historical costs known. Removed two visually confirmed scroll-overlap
  rows; twelve resource notifications remain reviewed exclusions. The last report
  covered October 12; the established weekday baseline assigns October 13–17 as
  5, 5, 6, 4, and 6 sales, using `manual_estimated_date`. Dates and daily profit/timing
  metrics are estimates; charts currently show assigned dates without badges.
  Replay checkpoint: ignored
  `data/reports/manual-screenshot-sales-2026-10-18-230550428436Z.json`, committed
  after backup, rehearsal, and saved-state verification. Exactly 26 listings changed,
  no observations appended, original starts/unrelated tables/PC database preserved;
  Blair now has 827 sold and 203 active listings. Slack originals remain available.
- On October 12, the two newest Slack sales screenshots (`IMG_9547.png` and
  `IMG_9548.png`) committed 15 exact active equipment sales for 695,000 kamas.
  The previous committed report covers October 11, so this batch uses the single
  October 12 reporting day and `manual` at the Slack parent timestamp. The time is
  a reporting proxy; individual sale times and resulting timing metrics are
  estimates. No price corrections were needed; all historical costs are known.
  Thirty-four resource notifications remain outside the approved professions;
  one clipped fragment was excluded. Repeated complete occurrences were preserved,
  with no visually confirmed overlap. The private replay checkpoint is
  `data/reports/manual-screenshot-sales-2026-10-12.json`, status `committed`.
  Verified evidence, an online backup, and an isolated rehearsal preceded the
  atomic update. Saved-state checks confirm exactly 15 listings changed, no price
  observations appended, unrelated data preserved, and 801 sold/229 active.
  Slack originals remain available; no corresponding Downloads files were present.
  Direct manual reconciliation does not change Slack worker confirmation gates or
  manufacture capture records. No Slack message or hosted publication was sent.
- On October 10, Downloads screenshots `IMG_9539.png` and `IMG_9540.png` committed
  44 existing equipment listings totaling 2,031,000 kamas. Following the user's
  request and established interval convention, allocated October 6–10 as
  8, 9, 10, 7, and 10 sales respectively. All dates use `manual_estimated_date`;
  actual screenshot prices are preserved, and all historical cost snapshots are
  known, though date-dependent costs/profits also depend on the estimated dates.
  No price corrections or confirmed screenshot overlap; three unidentified
  expirations and an unreadable clipped top fragment caused no changes. The ignored
  audit is `data/reports/manual-screenshot-sales-2026-10-10.json`. Do not replay it.
  An integrity-checked backup and isolated rehearsal preceded the atomic update.
  Saved-state checks confirm only those 44 listings changed, no observations were
  appended, original starts and unrelated tables were preserved, and counts are
  776 sold/186 active. Existing manual changes since the October 5 note were retained.
- The October 4 sales catch-up committed 124 matched equipment notifications
  from September 10 through October 4, totaling 8,293,900 kamas. The private audit is
  `data/reports/manual-screenshot-sales-2026-10-04.json`, with a readable review at
  `data/reports/sales-catch-up-2026-10-04.md`. Do not replay these screenshots.
  The user approved treating each dated batch as all sales since the preceding
  dated login, allocating from the following day through the labeled date.
  The weekday baseline uses mean daily sale counts for August 22 through
  September 12, correcting for unequal weekday exposure and excluding the partial
  first operational day. Fifty-one multi-day assignments retain screenshot dates
  in the private audit and use `manual_estimated_date` sale lineage; 73 single-day
  assignments use `manual`. Existing charts display assigned dates without estimate
  badges. Do not train later weekday estimates on imputed dates. Five screenshot
  price corrections appended observations; ten historical costs remain unknown.
  An integrity-checked online backup preceded the atomic update. Table-level checks
  confirmed exactly the planned changes; live SQLite has 707 sold and 205 active
  listings, with all existing price observations and unrelated tables preserved.
- On October 5, `IMG_9529.png` from Downloads committed 11 exact active equipment
  sales totaling 734,000 kamas at its 19:23:44 Pacific save time. Royal Indigo
  Amublop was corrected from 69,000 to 68,000 through one append-only observation;
  all 11 historical recipe costs were captured. Five unidentified expiration
  notices left active listings unchanged. The ignored audit is
  `data/reports/manual-screenshot-sales-2026-10-05.json`; consult its evidence hash
  before replay. An integrity-checked online backup preceded the atomic update.
  Saved-state verification confirmed only the planned listing changes and appended
  observation, with existing observations and unrelated tables unchanged. Live
  counts after this batch are 728 sold and 211 active listings.
- The 2026-09-09 Downloads reconciliation recorded 51 exact-price active listings:
  23 for September 8 and 28 for September 9. Filename dates override file save
  dates; prior-day sales use 23:59:59 Pacific and same-day sales use screenshot
  save times. Kido Rear Feather, Nelween Essence, and Dragomilk remain outside the
  approved profession scope. Seven historical recipe costs remain unknown.
  The ignored `data/reports/manual-screenshot-sales-2026-09-09.json` contains the
  evidence hashes, committed listing IDs, backup, and verification; consult it
  before replaying these screenshots.
- The 2026-09-07 Downloads reconciliation marked 57 existing listings sold. Hairy
  Cloak has two active catalog identities (Cloak and Ceremonial Cape), so its
  notification remains pending explicit identity confirmation even though only
  Ceremonial Cape has an active Sales listing. The private reconciliation report
  is `data/reports/manual-screenshot-sales-2026-09-07.json`; consult it before replay.
- A 2026-08-29 screenshot reconciliation completed three exact active matches for
  270,000 kamas. A fourth visible message, Minoskito Skin at 1,517 kamas, remained
  unchanged because the catalog item had no Sales listing; screenshot evidence does
  not authorize fabricating a missing listing.
- The approved Slack screenshot automation design uses a private, single-owner
  `#dofus-touch` channel and a separate local Socket Mode worker. Each top-level
  image message explicitly selects `sold` or `market`; the vision model extracts
  ordered names and prices only, while deterministic services own catalog identity,
  latest-recipe/profession scope, deterministic active-listing reconciliation,
  authorization, backups, and one-transaction writes. Both actions begin
  confirmation-required and may graduate independently only after private evaluation
  and 20 error-free live confirmed batches.
- `sold` reserves the oldest exact active item-and-price listings first, then uses the
  oldest remaining active exact-item listings for unmatched prices. Confirmation
  appends `slack_sold_capture` quantity-one price observations for corrections,
  updates the Sales Prices, marks the listings sold, and snapshots recipe cost at the
  Slack parent timestamp in the same transaction. It never fabricates a missing
  listing. `market` compares exact active item-and-price occurrence counts and creates
  only missing listings and linked append-only observations; it never reprices,
  removes extras, marks sold, or creates catalog/recipe data. Exact non-craftable or
  unapproved-profession rows are visibly out of scope, while unresolved/ambiguous
  names and invalid in-scope rows require review.
- Slack screenshots, identifiers, captions, raw model responses, and local capture
  audit tables remain ignored and out of BigQuery/dbt. Append-only local
  capture-to-listing action history handles create, sell, reopen, and re-sell
  lifecycles; only nullable provider-neutral current lineage on normalized sale
  listings may enter the operational snapshot.
- The confirmation-required Slack worker is implemented as a separate
  `dofus-slack-worker` process using Slack Bolt Socket Mode and a local Codex CLI
  structured-image bridge authenticated through the owner's saved ChatGPT login; no
  OpenAI API key or Python SDK is required. Each model call is ephemeral, ignores user
  config and rules, disables shell/multi-agent/view-image/web-search tools, uses a
  read-only temporary workspace, and receives an allowlisted environment without
  Slack or application secrets. Validated hash-addressed evidence, durable SQLite
  leases/retries, owner-only buttons, deterministic reconciliation, pre-write backups,
  and atomic Sales commits remain unchanged. The executable rejects either auto-commit
  flag when true. Clicking an owner-only `sold` or `market` action button immediately
  replaces the controls with an hourglass processing status, and the next preview or
  terminal review result updates that same message.
- The private ignored `sold` gold case passed the live ChatGPT-authenticated Codex
  evaluation 1/1 with zero false positives on 2026-08-29. The controlled Slack pilot
  began on 2026-08-31 with one end-to-end confirmed `sold` batch that committed 18
  listing changes; the 20-batch autonomy gate remains unmet. No labeled marketplace
  screenshot exists, so live `market` image extraction is hard-disabled and routes
  to `needs_review` without a model call or Sales write. Do not remove that gate or
  enable autonomy until the approved action-specific evaluation and pilot criteria
  are met. The 2026-09-01 `sold` price-correction expansion remains confirmation-only
  and must be represented in the private evaluation before any later autonomy review.
- A committed Slack `sold` receipt replaces the generic listing-change count with
  listings sold, total recorded sales revenue, total known cost and profit, explicit
  cost coverage, affected items with no remaining active listing, and aggregated
  out-of-scope screenshot rows. Unknown recipe-cost snapshots remain excluded from
  both cost and profit, and market plus nonterminal receipts retain their existing
  behavior. This requires no schema or Slack-permission change.
- The canonical ignored `data/app/dofus_touch.sqlite3` database was backed up and
  migrated from Alembic `0008` to `0010` on 2026-08-29 after the new listing-lineage
  columns caused `/sales` to fail against the old schema. Preexisting listing content,
  counts, statuses, prices, and timestamps were unchanged; `/sales` returned HTTP 200
  against the already-running web process after the migration.
- On 2026-08-30, an explicit user entry atomically marked three exact active listings
  sold for the 2026-08-29 Pacific date. Duplicate identical active listings were
  resolved oldest-first with listing ID as the tie-breaker. The requested date had no
  time, so all three use 23:59:59 Pacific, which is after every selected listing start.
  Historical recipe cost was unavailable and remains null rather than being treated
  as zero. An ignored integrity-checked online backup precedes the update.
- On 2026-09-03, three user-provided sold-notification screenshots atomically marked
  49 exact active listings sold: 34 for the 2026-09-02 Pacific date and 15 for
  2026-09-03. The prior date uses 23:59:59 Pacific; the current date uses the
  screenshot's local save time. One screenshot-authoritative Sales Price correction
  was applied, one Hunter item remained out of the approved profession scope, and
  clipped boundary rows were excluded rather than guessed. Recipe cost at sale was
  available for 46 listings. An ignored integrity-checked online backup precedes the
  single transaction.
- On 2026-09-04, two user-provided sold-notification screenshots atomically marked
  20 exact active listings sold at their shared Pacific save time. The screenshots
  were separate character/login receipts rather than overlapping scroll captures.
  One Jellicape Sales Price was corrected from 57,000 to 56,000 kamas; all 20 sales
  have recipe-cost snapshots. Eighteen exact visible occurrences stayed unchanged
  because they were non-craftable or outside the approved Tailor, Shoemaker, and
  Jeweller professions. An ignored integrity-checked online backup precedes the
  transaction.
- Item Search Current Price cells and the Item-menu Price Priorities page both append
  audited quantity-one price observations on Enter or blur and never create Sales
  listings. Price Priorities considers the crafted output and every resolved
  ingredient price to be blockers for complete profit. It ranks missing items by
  recipes immediately unlocked, then completed Sales across those outputs, affected
  recipe count, total affected-output Sales, and item name. Recipes with unresolved
  ingredient identities are excluded because price entry alone cannot complete them.
- Combined Shopping List rows receive a light, theme-aware warning highlight when
  the ingredient's current price observation is 10 or more calendar days old. This
  visual review threshold is independent of the existing 7-day Stale price status.
  In that table, Current price uses the normal theme text color while Stale price and
  Missing price retain the warning color.
- On 2026-09-05, two Downloads screenshots atomically marked 34 exact active
  listings sold using their Pacific save times. One screenshot-authoritative price
  correction was applied and all 34 recipe costs were captured. Fifteen visible
  occurrences remained outside the approved professions; the ambiguous Sapphire
  name was left unresolved after verifying every exact candidate was out of scope.
  The ignored reconciliation report retains the original plan and an
  integrity-checked pre-write backup supports recovery.

- On 2026-09-06, both Downloads screenshots atomically marked 26 exact active
  listings sold using their Pacific save times. One screenshot-authoritative price
  correction was applied; 25 sales have recipe-cost snapshots and one remains
  unknown. Nine notifications were non-craftable or outside the approved
  professions. An integrity-checked backup and reconciliation report remain ignored;
  verification confirmed exactly the planned listing changes and one appended
  price observation, with all other tables unchanged.

- Sales > Price Review (`/sales/price-review`) shows one row per active listing
  after fourteen Pacific calendar days since its latest relist, or its original
  Selling Since date when never repriced. Missing-price and one-kama listings
  remain eligible even without a markdown suggestion. Catalog-excluded items are
  omitted. Item names sort A–Z by default; eight data columns sort on the server,
  missing values stay last, and 50-row pages retain full due counts and listed value.
- Price Review reuses the existing append-only Sales price update: Enter, blur,
  or Apply suggestion records the relisted date, preserves Selling Since, and
  removes only that listing until another fourteen days pass. Item-level price entry
  does not reset listing age. Current recipe cost, estimated profit, and profit at
  the suggested price support review; More shows latest observed item price/date,
  category, completed-sale count, and suggestion basis. Missing costs remain unknown.
  Sorting and page state survive saves, and failed saves retain the entered price.

- Home now renders at `/` as the default UI page; the brand and Home navigation link
  return there. Its ordered daily checklist follows the user's routine: mark sales,
  list existing inventory, Today's Crafting Items, craft out-of-stock items, craft
  Profit Opportunities, then review the 7-day Dashboard. Task 2 uses the stable
  `list-inventory` key and links to `/sales#add-listing-heading`. Existing task
  keys and saved completion remain valid. Six core tasks become seven on weekly
  maintenance days. Progress and weekly task numbering derive from the task list.
  The user explicitly chose Monday Price Priorities and Friday relisting. Only the
  matching weekly task joins that day's checklist; the whole week remains visible.
- Home uses five read-only scalar queries for today's recorded sales/revenue, active
  listings/value, previously sold items with no active listing, latest sale, and
  listings due for the existing fourteen-Pacific-day price review. Task 3 links to
  Today's Crafting Items; Home does not load crafting recommendations or recipe
  cart scripts.
  Its snapshot counts still identify missing prices and exclude future-dated sales.
- Today's Crafting Items now lives at `/todays-crafting-items` under the Sales
  header, with its own active submenu entry and wide page layout. It uses up to
  four bulk reads for scoped current recipe economics and recent sales, avoiding
  historical recipe-cost reconstruction. It selects up to seven distinct fully
  priced recipes, all with zero
  active listings and positive current estimated profit, restricted to Shoemaker,
  Jeweller, and Tailor through level 60. The first two use the existing Out of Stock
  profit-at-last-sale-price ranking. Five further choices prioritize shared material
  types and the fewest new types against the growing batch, with current profit
  breaking ties. If restock/similar candidates run out, profitable recipes fill the
  remaining places; insufficient eligible inventory yields a shorter list.
  Current stock, prices, recipe versions, and catalog exclusions are recalculated
  on each crafting-page request. Browser Back refreshes that page instead of
  restoring stale rows; Home retains its original checklist restoration behavior.
  Each row shows its reason, shared/new type counts, current profit, and an existing
  calculator cart toggle with the cost-based quantity default. Desktop and mobile
  checks cover cart add/remove, quantity submission, checklist progress, and bounded
  table scrolling. The crafting-page render sample is about 0.6 seconds after SQL scope
  filtering; timings are observations rather than a performance guarantee.
- Home checklist completion is manual and browser-local (`dofus-home-checklist-v1`),
  keyed to the Pacific calendar date, with progress and an Up next link. It persists
  across refresh/navigation and synchronizes tabs. Stale-day pages reload at midnight
  or on return; prior-day checks do not carry over. Links never mark tasks complete.
  Storage failure leaves a usable in-memory checklist and shows a persistence message.
- No UI visit/click telemetry exists in the application. A read-only review of the
  available operational history found sales on every weekday, supporting the daily
  routine without inferring completion or preferred weekly maintenance days from
  import or batch timestamps. Home's contextual counts reflect operational records.
- Price Review rounds suggestions of at least 1,000 kamas to the nearest thousand
  (half-thousands round up), capped at the largest thousand below the current Sales
  Price. Sub-1,000 suggestions retain their positive original amount. Display,
  suggestion sorting, estimated suggestion profit, and Apply suggestion use the
  same rounded value; manual prices and Sales Activity suggestions are unchanged.

- Price Review has a read-only Sales Price column and a separate blank Relist Price
  field. Enter or blur saves the entered price (including an intentional same-price
  relist) and records the relisted date. Rounded Apply suggestion remains available.
- Alembic `0011` adds nullable `sale_listings.price_review_snoozed_until`. Action >
  Snooze 7 days hides only the selected due listing until exactly seven days after
  the click, without changing price, price history, Selling Since, or Relisted Date.
  Repricing clears snooze and starts a fresh 14-Pacific-calendar-day review period.
  Home counts and shared Activity/Dashboard/Insights review reminders respect snooze
  and the 14-day threshold. Duplicate/stale snoozes and sold/young listings are rejected.
- The canonical database was backed up and migrated to `0011`; integrity and foreign
  key checks passed, every preexisting value was preserved, and all snooze values
  initially remained null. The raw snapshot contract includes the nullable timestamp;
  the existing loader can append it to BigQuery raw tables during a later authorized
  sync. No hosted sync was performed as part of this change.

- Dashboard accepts URL-backed Category multi-select (OR) and normalized item-name
  substring (AND) filters across current/prior periods, all metrics/charts, top items,
  latest sale, and all-date active inventory. Time-window links retain the filters;
  clearing them retains the selected period. Choices come from sales and inventory.
- Daily Realized Profit plots each day's known-profit subtotal, matching the headline
  and daily table. All plotted days use a uniform solid line and filled points,
  including days with incomplete costs. Coverage/subtotal details remain in readouts;
  consecutive partial days remain connected. Only wholly unknown profit creates
  gaps and a marker below the plot.
  No-sale days remain zero and real losses remain negative. The August 22 value
  covers only 5 of 39 sales and must be labeled as a subtotal, not a full daily result.

- Price Review, Sales Activity, Recipes, Recipe Calculator Sale Price Each, and
  Sales price filters use thousands of kamas (77 = 77,000). Ingredient Per Unit
  Price in item recipes and Recipe Calculator always uses full kamas (77 = 77),
  including any craftable intermediate ingredient. Price Priorities Current Price
  always uses full kamas, including craftable items. Item Search/detail uses thousands
  for items with recipes and full kamas for other items; visible unit labels and
  page help state the distinction. Catalog search looks up recipe membership in
  one bulk query for its displayed items.
  Prefills and unchanged-value baselines follow the field's unit. Read-only amounts,
  history, totals, profit filters, storage, and JSON API values remain full kamas.
- HTML forms explicitly carry `price_unit=thousands` or `price_unit=kamas`; the shared web boundary uses
  exact Decimal conversion before existing whole-kama validation. Up to three
  decimal places are accepted; sub-kama values are rejected without rounding.
  Unmarked legacy forms and hidden Apply suggestion forms retain full-kama semantics.
  Calculator live projected sales and profit expand the entered price once; canonical
  API response amounts and stored observations never receive a second multiplier.

- Sales Activity shows the entry form alone before the first listing. Unfiltered
  daily totals distinguish an empty account and world from searches with no matches.
  Search listings and past sales starts collapsed, with a second disclosure for
  price, profit and dates. Active criteria and validation errors reveal the
  relevant controls.
- Every paginated table has bottom navigation: Item Search, Recipes, Price Review,
  Currently Selling, and Sold History. Both Sales Activity tables repeat their page
  number and Previous/Next controls above and below, preserving filters, sorting,
  and the other table's page.

- December 23 Tal Kasha uses only recipes from its latest completed Dofus 3
  release. Keep earlier imports for historical costing and provenance. Item
  detail exposes the release, its import verification date, and separate
  per-craft and preview quantities. `dofus-audit-pc-recipes` compares the
  operational recipe set with Teckium's English Dofus 3 Job XP data by Ankama ID.
  The local 3.8.4.9 refresh fixed Earthquake Shard and preserved sale and price
  rows. Teckium coverage differs from the app's market catalog, so compare
  one-sided entries separately from ingredient or profession-level differences.

- Muse coordinates Dofus application feedback in Slack #dofus-touch. The
  hosted 3.8.4.9 rollout preserved prior listing and price rows and was
  confirmed by both applications. Recipe costs exclude game averages and
  Touch benchmarks. Tal Kasha trusts legacy owner-observed sources and newly
  confirmed contributor observations, without reclassifying unverified legacy
  prices or rewriting completed-sale snapshots. Missing Prices filters the
  current recipe set and bulk entry appends only after a checked diff. Listing
  entry uses full kamas on Sales Activity, Price Review, and Recipe Calculator.

- December 23 follow-up with Muse made full kamas the display and entry unit on
  Item Search, item detail, Recipes, Recipe Calculator, Price Review, and Sales
  filters as well as listing forms. Legacy explicitly marked submissions retain
  their original conversion. Missing Prices shows stale and excluded estimated
  observations with source, observation date, and age for the selected recipe
  range. The Tal Kasha banner describes the benchmark exclusion.

- December 23 hosted recheck matched the authenticated item pages and API for
  Ab'ho Ring, Feudala Geta, Shika's Ears, and Ourobubble Ring to the active
  Dofus 3.8.4.9 rows. The Teckium comparison for profession levels 60–80
  found 340 shared recipes with identical ingredients, quantities, professions,
  and required levels, two output-name differences, and 12 hosted-only recipes.
  Use the per-craft column when verifying against recipe sources.

- December 23 Tal Kasha now gates deployment on an exact audit against the
  pinned client assets. Verification is per recipe. Ingredient row, source,
  recipe, or item-name changes clear verification, and unverified recipes stay
  out of operational costing and crafting. Use the offline release-to-release
  diff before changing the pin. Renames by Ankama ID retain linked prices and
  listings. Production 3.8.4.9 matched all 4,526 pinned recipe rows.

- December 23 the Tal Kasha Crafting Planner uses verified recipes, pinned item
  XP ratios, and trusted prices. It distinguishes the entered profession level
  from projected unlocks, caps automatic crafts per recipe at three by default,
  and keeps unpriced ingredients out of known shopping totals. Saved plans are
  private snapshots with independent status. Rebuild the ignored planner
  metadata when the active PC release changes.

- December 23 Tal Kasha Sales previews pasted sales and listings before writing.
  Sales match exact item names and per-piece prices. Listing review uses
  verified recipe costs and shows missing ingredients, conflicting active
  prices, and large changes from the last sale. Capacity is 182 with a warning
  at 170. Bulk receipts are account-private, and the latest operation can be
  undone while its affected rows still match. All prices use full kamas.

- December 24 Backups exports the signed-in account's records from the selected
  workspace. The price CSV contains current trusted ingredient contributions,
  and the versioned JSON also preserves older and invalidated contributions,
  listing and completed-sale records, and saved plans. Restore matches stable
  row IDs, reports protected records, and rechecks the preview in its write
  transaction. Older values stay historical unless the Prices opt-in appends
  a new manual observation. Daily account ZIPs are kept for 30 UTC dates. Use
  the documented pre-deploy command for integrity-checked operator backups of
  both SQLite databases before mutation. Hosted Alembic also snapshots the
  target database before a direct migration. Find Backups in the Data menu.

- December 24 Tal Kasha automation uses Google-authenticated token management
  and a Bearer-only API mount at `/api/automation/v1/`. Store 256-bit token
  secrets as SHA-256 digests and keep token and audit records out of workspace
  exports. The existing account is the ownership boundary. Bulk API writes
  require a one-use, token-specific, 15-minute preview receipt and recheck
  the operation in the same transaction as the write audit. Existing sales
  previews, warnings, and undo rules are shared with the UI. Recheck
  revocation before confirming any write. Current limit is 60 requests per
  token per minute. Scope the gateway rule exactly to the automation prefix.

- December 24 Tal Kasha price selection uses source and age confidence in the
  shared operational price repository. Different recent sources agreeing
  within 10% can corroborate a price once. At 14 full days a quote is stale.
  Fresh eligible quotes rank by confidence and recency. When all are stale,
  the newest eligible quote wins. The automation API reports protected
  observations, conflicts, weakest ingredient confidence, and a reprice queue
  weighted by the account's listing and plan ingredient demand. Provenance
  backfills require exact audit-batch and observation evidence.

- Bulk automation confirmations include the UUID and source of each saved
  price observation with its confidence and protection or conflict flags.
  Listing and sale receipts identify each listing separately. A completed
  sale points to its new sale observation, while the listing keeps its
  original observation. The older undo receipt fields remain compatible.

- December 24 delivery preference: deploy completed app changes to the hosted
  VPS, verify them there, and push project commits to `origin/main`.

- December 25 Tal Kasha listing evidence is private and append-only. Bulk listings
  and single-listing reprices can record a separate comparable ask, roll, source,
  and observed timestamp without changing ingredient price selection. New listing
  events link to immutable per-craft cost snapshots shared by equivalent units in
  one batch. An incomplete snapshot keeps realized profit unknown. Bulk sale
  times default to a window, and event history survives withdrawal and undo.
  Query through the scoped automation API. Migration 0018 leaves existing
  listing rows and historical costs intact. Full SQLite backups include the new
  tables, while the version 1 workspace ZIP keeps its previous scope.

- December 25 Tal Kasha overall craftable confidence combines the selected
  equipment price and cost-share-weighted ingredient quote scores 50/50.
  Missing prices cap the score at 40, and stale quotes retain their aged
  score and stale flag. Read-time calculation reuses confidence rules.
  The shared score feeds the scoped recipes, restock and rankings API and
  Gold/Silver/Bronze/Grey badges on the corresponding app tables.
  Recheck gain models a fresh manual confidence of 95 at fixed known prices.
  Online-only evidence from eligible contributors can inform the score
  without entering the trusted craft-cost calculation.

- December 25 delivery preference: after every completed Dofus implementation
  or update, post a verified handoff for Muse in Slack #dofus-touch. Include
  the change, checks, deployment and commit where applicable, and any limits.

- December 25 Tal Kasha confidence uses tier-colored ribbon medals with the
  numeric score centered. The reusable badge also appears beside scored item
  titles and refreshes along with the item detail on price invalidation.

- December 25 browser repricing uses the inline asking price on Sales Activity
  and Price Review. The secondary comparable-ask form was removed. Bulk Sales
  and scoped automation retain comparable quote capture.

- December 26 Tal Kasha automation bulk repricing shares the listing paste
  format and the single-listing price and history write path. It reserves
  active single-piece listings oldest first, caps each line at the available
  matches, and requires an item UUID for ambiguous names. The one-use preview
  binds selected listings, previous prices, and lifecycle evidence. Confirm
  applies the previewed matches and audit receipt in one transaction.

- December 26 Item Search shows Home-style cards for matching, priced,
  unpriced, and stale items in both worlds. Counts use the same selected
  prices as the table and cover all pages of the current filters. Stale
  prices are included in the priced count and use the shared freshness rules.

- December 26 the owner approved public price research for Tal Kasha only.
  Keep any existing website price. New dated public references use the
  low-confidence `online` source and carry the source URL and date. Match by
  Ankama ID and market. Online estimates stay outside trusted costs and
  Item Search coverage until an eligible price is observed.

- December 26 the local `dofus-market-recording` skill packages the Tal
  Kasha video workflow. Read the x1 offer in each item's market panel, keep
  recording hashes and receipts under ignored reports, and use the scoped
  bulk-price preview and confirm flow with `screenshot_pack` provenance.

- December 27 Tal Kasha automation bulk withdrawal matches exact asking
  prices on active single-piece listings, oldest first. It reports per-line
  mismatches and quantity shortfalls. Confirmation uses a one-use preview
  and the existing withdrawal path, retaining lifecycle evidence.

- December 27 Tal Kasha automation supports item name fragments before
  pagination on recipes, prices, and listings. Recipes put exact matches
  first. Read and write budgets are separate at 240 and 60 calls per minute.

- December 27 the Tal Kasha automation restock queue uses the latest comparable
  ask for the last sold roll and a complete replacement cost. The buy list
  combines the qualifying recipes on the returned page. Quantity caps use the
  comparable asking price.

- December 27 Tal Kasha automation stale price alerts use the selected
  replacement-cost quote for ingredients and the latest comparable ask per
  equipment roll. The default age limits are seven days and 24 hours.

- December 27 Tal Kasha profit analytics use historical unit costs and
  include costed active stock in the capital-days denominator. Price tests
  use recorded listing cohorts with 24- and 48-hour cutoffs by initial
  ask and roll, distinguishing uncertain timing and incomplete windows.

- December 27 the Tal Kasha inventory reconciliation endpoint compares a
  full physical count with active listing lot units. It reports missing and
  extra listed units and keeps ambiguous names out of automatic matching.

- December 27 Tal Kasha Kamas entries are private and append one confirmed
  before/after balance per saved crafting plan. Variance uses the plan's saved
  purchase estimate when complete. Overspend can flag stale ingredient quotes
  as leads. The saved calculation is immutable, and schema revision is 0019.

- December 27 Tal Kasha bulk price corrections support `force: true` with an
  owner token explicitly granted `write:prices` and `write:prices:force`.
  Repeat force, prices, and sources at confirmation. The confirmed observation
  keeps its original source, links to its automation audit, and takes priority
  while fresh. A newer owner manual price can supersede it. Previous prices
  stay in history. Schema revision 0020 stores the audit link. Workspace ZIP
  restores preserve price history and sources but omit override priority.

- The December 27 15:10 Tal Kasha equipment clip is already imported. Use the
  recording hash and receipt under `data/reports/market-recording-20261227-151005/`
  to avoid replaying it. Caracape still matches two active catalog identities
  with the same name. The name-based bulk price endpoint cannot disambiguate it.

- The December 27 16:07 Tal Kasha equipment clip is also imported. Its hash,
  transcript and confirmation receipt are under
  `data/reports/market-recording-20261227-160725/`.
