#!/usr/bin/env bash
# Builds the project's Airflow image and imports the DAGs in it, with no network.
set -euo pipefail
cd "$(dirname "$0")/.."

docker build --quiet --tag blr-air-weather-airflow:ci .
docker run --rm --network none \
  --volume "$PWD/dags:/opt/airflow/dags:ro" \
  --volume "$PWD/src:/opt/pipeline/src:ro" \
  --volume "$PWD/scripts:/opt/scripts:ro" \
  --env PYTHONPATH=/opt/pipeline/src \
  --env AIRFLOW__CORE__LOAD_EXAMPLES=false \
  blr-air-weather-airflow:ci python /opt/scripts/check_dag_import.py
