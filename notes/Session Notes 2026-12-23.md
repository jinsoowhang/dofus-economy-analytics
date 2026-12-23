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
