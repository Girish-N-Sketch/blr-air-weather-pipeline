#!/usr/bin/env bash
# Runs the load, dbt build and export on saved API responses. No network calls.
# Everything is written to a temporary folder, so the real warehouse is untouched.
set -euo pipefail
cd "$(dirname "$0")/.."

day=2026-12-20
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT

mkdir -p "$work/raw/weather" "$work/raw/air_quality"
cp "tests/fixtures/weather_$day.json" "$work/raw/weather/$day.json"
cp "tests/fixtures/air_quality_$day.json" "$work/raw/air_quality/$day.json"

export DUCKDB_PATH="$work/warehouse.duckdb"
export DO_NOT_TRACK=1 # stops dbt sending usage statistics
export PYTHONPATH=src

python -m pipeline.load_raw --date "$day" --raw-dir "$work/raw"
dbt build --project-dir dbt --profiles-dir dbt \
  --target-path "$work/target" --log-path "$work/logs" \
  --vars "{load_date: \"$day\"}"
python -m pipeline.export --out "$work/daily_summary.parquet"
