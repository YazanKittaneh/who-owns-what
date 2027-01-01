# Ops Runbook

Last validated: 2026-04-09

This runbook is the canonical repo-specific guide for refreshing data, validating the build, checking coverage, and recovering from common failure modes.

## Current State

- Core, supplemental, and expansion refreshes are separate commands.
- All loaders now write `data_load_audit` rows with `success`, `skipped`, or `failed` status.
- `/api/health/` and token-protected `/api/admin/data-coverage` are the quickest runtime verification endpoints.

## Desired State

- One documented refresh sequence.
- Consistent audits across all loaders.
- Clear smoke checks and recovery steps.

## Required Changes

- Extend loader audits beyond expansion datasets.
- Protect admin endpoints before exposing them more broadly.
- Add automated data-quality checks and smoke tests.

## Preconditions

- `DATABASE_URL` must be set.
- `ADMIN_API_TOKEN` should be set for admin-only API access. If omitted, the app falls back to `ALERTS_API_TOKEN`.
- For Socrata fetches, `SOCRATA_APP_TOKEN` is recommended.
- Ensure enough free disk exists before deep-history fetches, especially for `chi_311` and `chi_owners`.
- In the production Docker stack, use one-off `docker compose ... run -v "$PWD/data:/app/data" api ...` refreshes because `.dockerignore` excludes `data/` from the image.

## Standard Refresh Sequence

### 1. Refresh core Chicago CSVs

```bash
python scripts/fetch_chi_data.py --output-dir data
```

Owner-history examples:

```bash
python scripts/fetch_chi_data.py --datasets chi_owners --chi-owners-years latest --output-dir data
python scripts/fetch_chi_data.py --datasets chi_owners --chi-owners-years 2024-2026 --output-dir data
python scripts/fetch_chi_data.py --datasets chi_owners --chi-owners-years all --output-dir data
```

The fetcher warns when you request `all` years or large bounded ranges. Prefer bounded ranges first and use `--resume` for interrupted backfills.

### 2. Load everything into production

Run on the production host, after the release that contains the script:

```bash
sh scripts/load_prod_data.sh --first-load /root/who-owns-what/data  # an empty database
sh scripts/load_prod_data.sh /root/who-owns-what/data               # later refreshes
```

It fills the database that the running `who-owns-what-prod` API uses, then checks
`/api/health/data/`. Set `WOW_PROJECT` to use it on another stack. Sections 3 and
4 are only for loading one package by itself. A weekly refresh is refused until a
first load has finished; after an interrupted one, run `--first-load` again.

**Before production gets its data, the owner decides what the site shows of a
property owner's mailing address.** It comes from the assessor's public record, and
for a person it is often their home. Today the property page, the API and the CSV
download all show it.

The first load needs a complete business licence file. The copy downloaded on
2026-03-30 stops partway (739,745 of 1,192,014 rows), and the loader refuses it.
Replace it first; `curl` fails, and keeps the old file, if the download is cut off:

```bash
cd /root/who-owns-what/data/supplemental-20260329/corporate
curl -fL -o licenses.part "https://data.cityofchicago.org/api/v3/views/r5kz-chrr/export.csv?accessType=DOWNLOAD" &&
  mv licenses.part chicago_business_licenses.csv
```

A missing, empty or cut-off CSV leaves the existing table alone. So does a core file
with less than a third of the current rows, and a supplemental file with fewer rows
than its source listed (`source_rows` in the loaders). Set `WOW_ALLOW_SHRINK=1` to
load one anyway.

This rebuilds the objects defined by `who-owns-what.yml`, including:

- `wow_parcels`
- `wow_portfolios`
- `wow_indicators`
- `wow_building_history`
- SQL functions used by the address APIs

### 3. Load supplemental package

```bash
docker compose --project-name who-owns-what-prod -f docker-compose.prod.yml --profile with-cloudflare run --rm -T \
  -v "$PWD/data:/app/data" \
  api python scripts/load_supplemental_data.py --data-dir data/supplemental-20260329
```

### 4. Refresh and load expansion datasets

```bash
python scripts/fetch_source_expansion.py --output-dir data/supplemental-20260331
python scripts/parse_ihs_html.py
python scripts/extract_woodstock_metadata.py
python scripts/scrape_bor_decisions.py
docker compose --project-name who-owns-what-prod -f docker-compose.prod.yml --profile with-cloudflare run --rm -T \
  -v "$PWD/data:/app/data" \
  api python scripts/load_source_expansion.py --data-dir data/supplemental-20260331
```

## Validation Commands

### Backend and data

```bash
pytest
black --check .
flake8
mypy .
```

### Frontend

```bash
yarn --cwd client build
yarn --cwd client test --watchAll=false
yarn --cwd client typecheck
yarn --cwd client prettier:check
```

### Runtime smoke checks

```bash
curl http://127.0.0.1:8000/api/health/        # the app can reach its database
curl -i http://127.0.0.1:8000/api/health/data/  # 200 when data is loaded, 503 lists what is missing
curl 'http://127.0.0.1:8000/api/address/search?q=118%20n%20clark'
curl 'http://127.0.0.1:8000/api/address?pin=<PIN_FROM_SEARCH>'
curl 'http://127.0.0.1:8000/api/address/indicatorhistory?pin=<PIN_FROM_SEARCH>'
curl -H "Authorization: Token $ADMIN_API_TOKEN" http://127.0.0.1:8000/api/admin/data-coverage
```

## How To Inspect Data Coverage

- Primary endpoint: `GET /api/admin/data-coverage`
- Verify:
  - table presence
  - row counts
  - min and max year for datasets with time coverage
  - `data_load_audit` entries for core, supplemental, and expansion datasets
  - explicit missing or partial reasons for blocked sources

## How To Verify Freshness

- Check the latest timestamps returned by `/api/admin/data-coverage`.
- Inspect the newest `data_load_audit` rows and confirm the latest `run_id` includes the expected core, supplemental, and expansion loader batches.
- Cross-check staged files in `data/` and `data/supplemental-*` with the refresh run you just executed.
- For IHS, verify that `wow/sql/address_indicatorhistory_chi_with_ihs.sql` is still the active Chicago timeline path.

## How To Roll Back A Release

Revert the merge on `master` and let the deploy run. Do not just start the previous
image: the compose file gives the API settings that only the matching code knows.
Data loaded since then stays. A release from before `wow_building_history` answers
503 for timelines until its own table is rebuilt, which takes a while:

```bash
docker exec -i who-owns-what-prod-db-1 sh -c 'psql -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" "$POSTGRES_DB"' \
  < sql/create_indicatorhistory_table.sql  # from the reverted checkout
```

## Recovery Steps

### Core build fails during `builddb`

- Confirm `DATABASE_URL` is correct.
- Check that raw CSVs exist in `data/`.
- Re-run the failed source fetch for the affected dataset.
- Re-run the mounted one-off rebuild command for `dbtool.py builddb --update`.

### Supplemental load fails

- Confirm the expected files exist under `data/supplemental-20260329/`.
- Re-run the mounted one-off supplemental loader command.
- If only summaries need rebuild, use `--summaries-only`.

### Expansion load fails

- Check whether the normalized files exist under `data/supplemental-20260331/normalized/`.
- Re-run the relevant normalization step.
- Re-run the mounted one-off expansion loader command.
- Inspect `data_load_audit` for `success` vs `skipped` rows.

### Timeline loses IHS data

- Confirm `ihs_indicators` exists and is populated.
- Confirm the API is still using `wow/sql/address_indicatorhistory_chi_with_ihs.sql`.
- If the table is missing, Chicago timeline should fall back to `wow/sql/address_indicatorhistory_chi.sql`.

## Common Issues

| Symptom | Likely cause | Check |
|---|---|---|
| Empty address search from WoW tables | Derived tables missing | confirm `wow_parcels` exists; fallback search should still work |
| Missing recorder or tax-sale columns in address responses | Supplemental summaries not loaded | rerun `load_supplemental_data.py` |
| No IHS metrics in timeline | `ihs_indicators` missing or stale | rerun expansion load and coverage check |
| Coverage endpoint returns 401 | missing or wrong `ADMIN_API_TOKEN` | retry with `Authorization: Token $ADMIN_API_TOKEN` |
| Chicago UI shows NYC concepts | frontend still using legacy fields and copy | audit `UsefulLinks.tsx`, `PortfolioTable.tsx`, `PortfolioFilters.tsx`, `IndicatorsDatasets.tsx` |

## Production Docker Commands

```bash
docker compose --project-name who-owns-what-prod -f docker-compose.prod.yml --profile with-cloudflare exec -T db \
  psql -U wow -d wow -c 'CREATE EXTENSION IF NOT EXISTS pg_trgm;'

docker compose --project-name who-owns-what-prod -f docker-compose.prod.yml --profile with-cloudflare run --rm -T \
  -v "$PWD/data:/app/data" \
  api \
  python dbtool.py builddb --update

docker compose --project-name who-owns-what-prod -f docker-compose.prod.yml --profile with-cloudflare run --rm -T \
  -v "$PWD/data:/app/data" \
  api \
  python scripts/load_supplemental_data.py --data-dir data/supplemental-20260329

docker compose --project-name who-owns-what-prod -f docker-compose.prod.yml --profile with-cloudflare run --rm -T \
  -v "$PWD/data:/app/data" \
  api \
  python scripts/load_source_expansion.py --data-dir data/supplemental-20260331
```

## Notes

- The current health endpoint is `/api/health/`, not `/health/`. Containers and deploys use it, so it stays green on an empty database. Point uptime monitoring at `/api/health/data/`.
- This task does not change data placement, backup paths, or retention behavior, so `docs/data-storage-map.md` did not require an update.
