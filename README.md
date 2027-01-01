# Bengaluru weather and air quality pipeline

Daily batch pipeline: Open-Meteo APIs, Airflow, dbt, DuckDB, Docker Compose.

**Status:** milestone 0 (project setup).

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
- DuckDB 2.0.1 passed a smoke test with dbt-duckdb 1.12.0 (incremental
  delete+insert run twice, JSON read, Parquet export, UTC to IST), so the
  1.5.6 fallback was not needed.
- In DuckDB 2.0, Python relations have no `fetchone()`
  ([migration guide](https://duckdb.org/docs/2.0/clients/python/migration)).
  Use `connection.execute(query).fetchone()`.
