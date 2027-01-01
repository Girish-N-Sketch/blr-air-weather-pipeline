# Bengaluru weather and air quality pipeline

Daily batch pipeline: Open-Meteo APIs, Airflow, dbt, DuckDB, Docker Compose.

**Status:** milestone 9 (continuous integration).

## Setup

```bash
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt
dbt debug --project-dir dbt --profiles-dir dbt
```

Run commands from the repo root: the database path is relative to it.

## Decisions

- A "date" is a calendar day in IST (Asia/Kolkata).
- Each run loads the date 6 days earlier. There is one location.
- The backfill starts at 2023-01-01, to cover whole calendar years.
- DuckDB 2.0.1 passed a smoke test with dbt-duckdb 1.12.0 (incremental
  delete+insert run twice, JSON read, Parquet export, UTC to IST), so the
  1.5.6 fallback was not needed.
- In DuckDB 2.0, Python relations have no `fetchone()`
  ([migration guide](https://duckdb.org/docs/2.0/clients/python/migration)).
  Use `connection.execute(query).fetchone()`.

## Extract one day

```bash
PYTHONPATH=src python -m pipeline.extract                    # IST today minus 6 days
PYTHONPATH=src python -m pipeline.extract --date 2026-12-20  # a chosen IST date
pytest                                                       # offline tests
```

Air quality data for this location starts on 2022-08-04; the first date with
every variable complete is 2022-08-06 (checked with real requests, 2027-01-01).

## Load the raw table

```bash
PYTHONPATH=src python -m pipeline.load_raw --date 2026-12-20  # after extracting it
```

`raw.api_responses` holds one row per location, source and IST date. Loading a
date again replaces its rows inside one transaction.

## Staging models

```bash
# after extracting and loading a date
dbt build --project-dir dbt --profiles-dir dbt --vars '{load_date: "2026-12-20"}'
# rebuild every loaded date (no load_date needed)
dbt build --project-dir dbt --profiles-dir dbt --full-refresh
```

`stg_weather_hourly` and `stg_air_quality_hourly` turn the raw JSON into one row
per hour. Times are converted with `timezone('Asia/Kolkata', ...)`, so results
do not depend on the machine's or session's time zone. Tests require 24 unique
hours per date and a converted date equal to the requested date.

## Star schema and table grains

| Table | One row per |
|---|---|
| `raw.api_responses` | location, source and IST date |
| `stg_weather_hourly` | location and IST hour |
| `stg_air_quality_hourly` | location and IST hour |
| `int_hourly_conditions` | location and IST hour |
| `fact_hourly_conditions` | location and IST hour |
| `mart_daily_summary` | location and IST date |
| `dim_date` | IST date (2023 to 2030) |
| `dim_time` | hour of day |
| `dim_location` | location |
| `dim_weather_code` | weather code |

An incremental run replaces only `load_date` for each location. The join in
`int_hourly_conditions` is tested first, so a missing hour, a missing source or
an unknown weather code stops the fact table from being written. The fact
table's own relationship tests run after the write, as a second check.

## Run with Airflow

```bash
cp .env.example .env        # then replace every change-me
docker compose up -d --build
```

Open http://localhost:8080, sign in with the admin user from `.env`, and unpause
`weather_air_daily`. It runs at 06:00 IST.

- **Load date:** the `load_date` parameter if given; otherwise the run's IST date
  minus 6 days. The run's time is its logical date, or `run_after` when a manual
  run has none. The current clock is never used.
- **One writer:** `load_raw` and `dbt_build` share the 1-slot `duckdb` pool.
- Do not run `dbt` or the loader on your computer while a run is writing.
- `docker compose down` stops everything and keeps the data.

## Backfill

```bash
docker compose exec airflow-scheduler airflow backfill create \
  --dag-id weather_air_daily \
  --from-date 2023-01-07T06:00:00+05:30 --to-date 2027-01-01T06:00:00+05:30 \
  --max-active-runs 2
```

The dates are run dates. Each run loads the date 6 days earlier, so this covers
2023-01-01 to 2026-12-26. By default only missing runs are created. To retry
failed dates, add `--reprocess-behavior failed`.

A running backfill can be paused and resumed with
`PUT /api/v2/backfills/{id}/pause` and `/unpause`. Runs in progress finish and
no new ones start. Stopping Docker in the middle of a backfill has not been
tested.

Measured on 2027-01-01, on one Apple Silicon Mac:

| Measure | Result |
|---|---|
| New runs (8 of the 1,456 dates were already loaded) | 1,448, all succeeded |
| Duration, including a pause of about 1.5 minutes | 2 h 12 min 35 s |
| Runs that needed a second `extract` attempt (timeouts) | 22 |
| Dates in `fact_hourly_conditions` | 1,456, none missing |
| Rows per date | 24 for every date |
| Fact rows | 34,944 |
| Duplicate fact keys / duplicate raw keys | 0 / 0 |
| Raw rows | 2,912 (1,456 per source) |

## Retries, timeouts and failures

| Task | Retries | Why | Time limit |
|---|---|---|---|
| `resolve_load_date` | 0 | no network or database | 5 min |
| `extract` | 3, base wait 30s, doubling | network errors are often temporary | 5 min |
| `load_raw` | 1, after 30s | the database may be briefly locked | 5 min |
| `dbt_build` | 0 | a failing data test fails again | 10 min |

Each API request allows 5s to connect and 30s between bytes of data. The 5s also
covers the TLS handshake, and a handshake that exceeds it is reported as
`Read timed out. (read timeout=5)`. In the task
log, search for `extract failed`, `WILL RETRY` or `FINAL FAILURE`. After a final
failure, later tasks are marked `upstream_failed`. Fix the cause, then clear the
failed task in the Airflow UI.

## Dashboard

```bash
streamlit run dashboard/app.py     # then open http://127.0.0.1:8501
```

The `dbt_build` task rebuilds `mart_daily_summary` and, only if every test
passed, exports it to `data/export/daily_summary.parquet`. The dashboard reads
that file and never opens the warehouse, so it does not block a load. Refresh the
page to see newly loaded data. To export by hand:
`PYTHONPATH=src python -m pipeline.export`.

- **US AQI:** the summary keeps the highest hourly value of each day. It is not
  an official daily AQI, and hourly values are never averaged.
- **Rainfall:** each hourly value is the total of the hour before it, so a day
  runs from 23:00 the previous day to 23:00.

To check the latest day's figures against the hourly data:

```sql
SELECT avg(pm2_5_ugm3), avg(temperature_c), sum(precipitation_mm), max(us_aqi)
FROM fact_hourly_conditions
WHERE date_key = (SELECT max(date_key) FROM fact_hourly_conditions);
```

## Continuous integration

[The workflow](.github/workflows/ci.yml) runs on pushes to `main` and on pull
requests. It needs no secrets, and the checks make no calls to Open-Meteo. The
same checks run on your computer, with the virtual environment active:

```bash
ruff check . && ruff format --check .
pytest                          # network connections are blocked in tests
scripts/dbt_build_fixtures.sh   # load, dbt build and export on saved responses
scripts/check_dag_import.sh     # needs Docker
```

Installing packages and building the image do use the network. Direct
dependencies are pinned; the packages they depend on are not.

## Data attribution

Weather and air quality data by [Open-Meteo](https://open-meteo.com/), licensed
CC BY 4.0. Air quality comes from CAMS ensemble data. Values are modelled, not
station measurements.
