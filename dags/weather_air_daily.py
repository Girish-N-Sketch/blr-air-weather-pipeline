"""Daily load of Bengaluru weather and air quality for one IST date."""

import pendulum
from airflow.providers.standard.operators.bash import BashOperator
from airflow.sdk import DAG, Param, get_current_context, task
from airflow.timetables.trigger import CronTriggerTimetable

from pipeline.extract import load_date_for

PYTHON = "/home/airflow/pipeline-venv/bin/python"
DBT = "/home/airflow/pipeline-venv/bin/dbt"
LOAD_DATE = "{{ ti.xcom_pull(task_ids='resolve_load_date') }}"

with DAG(
    dag_id="weather_air_daily",
    schedule=CronTriggerTimetable("0 6 * * *", timezone="Asia/Kolkata"),
    start_date=pendulum.datetime(2023, 1, 1, tz="Asia/Kolkata"),
    catchup=False,
    max_active_runs=2,
    params={
        "load_date": Param(
            None,
            type=["null", "string"],
            format="date",
            description="IST date to load. Empty means the run's IST date minus 6 days.",
        )
    },
):

    @task
    def resolve_load_date() -> str:
        context = get_current_context()
        # A run may have no logical date; run_after is stored on every run.
        run_time = context.get("logical_date") or context["dag_run"].run_after
        return load_date_for(run_time, context["params"]["load_date"]).isoformat()

    extract = BashOperator(
        task_id="extract",
        bash_command=f"{PYTHON} -m pipeline.extract --date {LOAD_DATE}",
        cwd="/opt/pipeline",
    )
    load_raw = BashOperator(
        task_id="load_raw",
        bash_command=f"{PYTHON} -m pipeline.load_raw --date {LOAD_DATE}",
        cwd="/opt/pipeline",
        pool="duckdb",
    )
    dbt_build = BashOperator(
        task_id="dbt_build",
        bash_command=(
            f"{DBT} build --project-dir dbt --profiles-dir dbt "
            f"""--vars '{{"load_date": "{LOAD_DATE}"}}'"""
        ),
        cwd="/opt/pipeline",
        pool="duckdb",
    )

    resolve_load_date() >> extract >> load_raw >> dbt_build
