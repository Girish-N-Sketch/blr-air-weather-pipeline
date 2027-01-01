"""Fail if Airflow cannot import the DAGs. Runs inside the Airflow image."""

import sys

from airflow.dag_processing.dagbag import DagBag

EXPECTED_TASKS = {"resolve_load_date", "extract", "load_raw", "dbt_build"}

bag = DagBag("/opt/airflow/dags")
if bag.import_errors:
    sys.exit(f"DAG import errors: {bag.import_errors}")

dag = bag.dags.get("weather_air_daily")
if dag is None or set(dag.task_ids) != EXPECTED_TASKS:
    sys.exit(f"weather_air_daily is missing or has unexpected tasks: {dag and dag.task_ids}")

print(f"imported weather_air_daily with tasks {sorted(dag.task_ids)}")
