# Bengaluru weather and air quality pipeline

A daily batch pipeline that collects hourly weather and air quality data for one
point in Bengaluru, models it as a star schema, and shows it on a small
dashboard.

Airflow runs it, dbt transforms and tests the data, DuckDB stores it, and
Docker Compose runs the services. Loading a date twice gives the same rows, and
old dates can be backfilled.

**All values are modelled, not measured.** They do not come from a sensor or
station in Bengaluru.

![Dashboard showing the latest loaded date, its headline figures and mean PM2.5 by month](docs/dashboard.png)

## Architecture

```mermaid
flowchart TB
    weather["Open-Meteo<br/>weather archive API"]
    air["Open-Meteo<br/>air quality API"]
    files[("JSON files<br/>data/raw")]
    weather -->|extract| files
    air -->|extract| files

    subgraph warehouse["DuckDB warehouse"]
        raw["raw.api_responses"]
        staging["staging views<br/>one row per hour"]
        joined["int_hourly_conditions<br/>weather + air quality"]
        dims["dimensions<br/>date, time, location, weather code"]
        fact["fact_hourly_conditions"]
        daily["mart_daily_summary"]
        raw -->|dbt| staging --> joined --> fact --> daily
        fact -.->|keys| dims
    end

    files -->|load_raw| raw
    daily -->|"export, only if all tests pass"| parquet[("Parquet file")]
    parquet --> dashboard["Streamlit dashboard"]
```

An Airflow DAG runs `resolve_load_date`, `extract`, `load_raw` and `dbt_build`
in that order, every day at 06:00 IST.

## Setup

You need Git, Python 3.12 and Docker with Compose. It was built and tested on
macOS (Apple Silicon) with about 8 GB of memory given to Docker. Running the
services on Linux or Windows has not been tested.

Run every command from the repository root.

**1. Get the code and install the pinned versions**

```bash
git clone https://github.com/Girish-N-Sketch/blr-air-weather-pipeline.git
cd blr-air-weather-pipeline
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt
pytest
```

**2. Create `.env` and start Airflow**

```bash
python3 scripts/make_env.py     # random passwords and keys, never committed
docker compose up -d --build --wait
```

**3. Turn the pipeline on and load one week**

```bash
docker compose exec airflow-scheduler airflow dags unpause weather_air_daily
docker compose exec airflow-scheduler airflow backfill create \
  --dag-id weather_air_daily \
  --from-date 2023-01-07T06:00:00+05:30 --to-date 2023-01-13T06:00:00+05:30 \
  --max-active-runs 2
```

Unpausing also starts a run for the latest date. Watch progress at
http://localhost:8080. The user is `admin`; the password is
`AIRFLOW_ADMIN_PASSWORD` in `.env`.

**4. Open the dashboard** once the runs have succeeded

```bash
streamlit run dashboard/app.py     # http://127.0.0.1:8501
```

Refresh the page to see newly loaded data. `docker compose down` stops the
services and keeps the data.

### Running a second copy

To run a copy beside an existing one, give it its own name and ports before
step 2. The name gives it separate containers and volumes.

```bash
export COMPOSE_PROJECT_NAME=blr-second AIRFLOW_PORT=8081
```

Then open Airflow on port 8081, and add `--server.port 8502` to the `streamlit`
command.

## What the dashboard shows

- The latest loaded date and its headline figures.
- **Monthly patterns**, with one sentence naming the highest and lowest PM2.5
  months in the chosen dates. Only complete months are compared, so a few days
  cannot stand in for a whole month.
- **Daily trends**, with PM2.5 drawn as a faint daily line under a 30-day
  rolling average. The average starts once 30 days of data exist.

## Design choices

| Choice | Why | Alternative |
|---|---|---|
| Each run loads the date 6 days earlier | The weather archive can lag by several days | Load yesterday and correct it later |
| A "date" is an IST calendar day | It is the day people in Bengaluru experience | UTC days, which split at 05:30 IST |
| The load date comes from the run's time, never the clock | Rerunning or backfilling a run loads the same date | Use today's date |
| Replace a date's rows in one transaction | Reruns cannot duplicate rows, and a failed load keeps the old ones | `MERGE` |
| Incremental fact table, filtered by load date | Old dates can be loaded after new ones | Filter on the newest timestamp |
| Test staging and the join before writing the fact | Missing hours and unknown weather codes never reach it | Test only after writing |
| One writer at a time (1-slot Airflow pool) | A DuckDB file allows one writing process | Postgres as the warehouse |
| Dashboard reads Parquet | It never opens the warehouse, so it cannot block a load | Query DuckDB directly |
| dbt in its own virtual environment | Avoids dependency clashes with Airflow | A separate dbt container |
| LocalExecutor | Fewer containers | CeleryExecutor with workers |

## Data model

| Table | One row per |
|---|---|
| `raw.api_responses` | location, source and IST date |
| `stg_weather_hourly`, `stg_air_quality_hourly` | location and IST hour |
| `int_hourly_conditions`, `fact_hourly_conditions` | location and IST hour |
| `mart_daily_summary` | location and IST date |
| `dim_date` | IST date (2023 to 2030) |
| `dim_time` | hour of day |
| `dim_location` | location |
| `dim_weather_code` | weather code |

- **Time zone:** SQL converts times with `timezone('Asia/Kolkata', ...)`, so
  results do not depend on the machine's time zone.
- **US AQI:** the daily summary keeps the highest hourly value. It is not an
  official daily AQI, and hourly values are never averaged.
- **Rainfall:** each hourly value is the total of the hour before it, so a day
  runs from 23:00 the previous day to 23:00.

## Measured results

Measured on 2027-01-01 on one Apple Silicon Mac.

**Backfill of 2023-01-01 to 2026-12-26**, two runs at a time:

| Measure | Result |
|---|---|
| New runs (8 of the 1,456 dates were already loaded) | 1,448, all succeeded |
| Duration, including a pause of about 1.5 minutes | 2 h 12 min 35 s |
| Runs that needed a second `extract` attempt (timeouts) | 22 |
| Dates in the fact table | 1,456, none missing, 24 rows each |
| Fact rows | 34,944 |
| Duplicate fact keys / duplicate raw keys | 0 / 0 |
| Raw rows | 2,912 (1,456 per source) |

**Retries**, with the air quality URL deliberately broken: four attempts, with
waits of 60s, 99s and 159s between them, then a final failure. Later tasks did
not run and the stored rows did not change.

**Continuous integration:** the first run on GitHub took about 3 minutes.

## Operating it

### Retries, timeouts and failures

| Task | Retries | Why | Time limit |
|---|---|---|---|
| `resolve_load_date` | 0 | no network or database | 5 min |
| `extract` | 3, base wait 30s, doubling | network errors are often temporary | 5 min |
| `load_raw` | 1, after 30s | the database may be briefly locked | 5 min |
| `dbt_build` | 0 | a failing data test fails again | 10 min |

Each API request allows 5s to connect and 30s between bytes of data. The 5s also
covers the TLS handshake, and a handshake that exceeds it is reported as
`Read timed out. (read timeout=5)`. In the task log, search for
`extract failed`, `WILL RETRY` or `FINAL FAILURE`. After a final failure, fix the
cause and clear the failed task in the Airflow UI.

### Backfill

The backfill dates are run dates: each run loads the date 6 days earlier. This
loads everything from 2023-01-01 to 2026-12-26:

```bash
docker compose exec airflow-scheduler airflow backfill create \
  --dag-id weather_air_daily \
  --from-date 2023-01-07T06:00:00+05:30 --to-date 2027-01-01T06:00:00+05:30 \
  --max-active-runs 2
```

By default only missing runs are created. To retry failed dates, add
`--reprocess-behavior failed`. A running backfill can be paused and resumed with
`PUT /api/v2/backfills/{id}/pause` and `/unpause`.

### Running steps by hand

Do not do this while an Airflow run is writing to the warehouse.

```bash
export PYTHONPATH=src
python -m pipeline.extract --date 2026-12-20
python -m pipeline.load_raw --date 2026-12-20
dbt build --project-dir dbt --profiles-dir dbt --vars '{load_date: "2026-12-20"}'
python -m pipeline.export
```

Add `--full-refresh` to `dbt build` to rebuild every loaded date.

## Tests and continuous integration

[The workflow](.github/workflows/ci.yml) runs on pushes to `main` and on pull
requests. It needs no secrets, and the checks make no calls to Open-Meteo:

```bash
ruff check . && ruff format --check .
pytest                          # network connections are blocked in tests
scripts/dbt_build_fixtures.sh   # load, dbt build and export on saved responses
scripts/check_dag_import.sh     # needs Docker
```

Installing packages and building the image do use the network.

## Limitations

- **Modelled data.** These are model outputs, not station readings.
- **Coarse air quality.** Open-Meteo lists its global air quality model at about
  45 km resolution. That this is what applies to India is our reading of its
  documentation. It cannot show differences between neighbourhoods.
- **One location**, and air quality history is short: the first complete day
  found for this point was 2022-08-06.
- **Six days behind** by design.
- **Runs only while your computer and Docker are on.** Missed days are not all
  caught up automatically; run a backfill for the gap.
- **No alerts.** Failures appear in the Airflow UI and logs only.
- **Single writer.** DuckDB suits this size, not many concurrent writers.
- **Partly pinned.** Direct dependencies are pinned; their dependencies are not.
- **Not tested:** stopping Docker in the middle of a backfill.
- **Free API terms.** Open-Meteo's free tier is for non-commercial use. Its
  pricing page is inconsistent about historical weather, so check the current
  terms before relying on it.

## Licence and data attribution

The code is under the [MIT licence](LICENSE). The licence does not cover the
data, including the saved API responses in `tests/fixtures/` and the figures in
the screenshot.

Weather and air quality data by [Open-Meteo](https://open-meteo.com/), licensed
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Air quality comes
from CAMS ensemble data.
