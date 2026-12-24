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
dofus_api "$base/plans"
dofus_api "$base/export" -o tal-kasha-export.zip
```

Each bulk write requires a dry run. Inspect the result, then send the same
payload with `"dry_run":false` and the returned `preview_id`. A preview receipt
expires after 15 minutes and can be used once. The API rechecks the data under a
write lock. Matching sales rows can apply together, and unmatched rows remain
untouched. Listing previews include cost warnings and enforce the 182-slot cap.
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
| `write:listings` | Bulk listings and listing undo |
| `write:sales` | Bulk sales and sale undo |
| `write:plans` | Plan creation and status changes |

| Status | Meaning |
| --- | --- |
| 401 | Missing, invalid, expired, or revoked credential |
| 403 | Wrong scope or workspace, or account approval required |
| 409 | Missing, used, or stale preview, or an undo conflict |
| 422 | Invalid data |
| 429 | 60 requests per token in one minute. Retry after the `Retry-After` interval. |

Errors include a `detail` string or an array of field-validation errors.
Confirmations and immediate undo return `rows_changed` and `audit_id`. Bulk sales
and listing confirmations also return an `undo_id` for the latest operation.
