# Bengaluru weather and air quality pipeline

Daily batch pipeline: Open-Meteo APIs, Airflow, dbt, DuckDB, Docker Compose.

**Status:** milestone 1 (extraction).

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

## Data attribution

Weather and air quality data by [Open-Meteo](https://open-meteo.com/), licensed
CC BY 4.0. Air quality comes from CAMS ensemble data. Values are modelled, not
station measurements.
