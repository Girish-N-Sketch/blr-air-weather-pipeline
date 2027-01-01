"""Daily load of Bengaluru weather and air quality for one IST date."""

import logging
from datetime import timedelta

import pendulum
from airflow.providers.standard.operators.bash import BashOperator
from airflow.sdk import DAG, Param, get_current_context, task
from airflow.timetables.trigger import CronTriggerTimetable

from pipeline.extract import load_date_for

PYTHON = "/home/airflow/pipeline-venv/bin/python"
DBT = "/home/airflow/pipeline-venv/bin/dbt"
LOAD_DATE = "{{ ti.xcom_pull(task_ids='resolve_load_date') }}"
log = logging.getLogger(__name__)


def describe(context) -> str:
    ti = context["ti"]
    load_date = ti.xcom_pull(task_ids="resolve_load_date")
    return (
        f"task={ti.task_id} load_date={load_date} attempt={ti.try_number} "
        f"error={context.get('exception')}"
    )


def log_retry(context) -> None:
    log.warning("WILL RETRY %s", describe(context))


def log_final_failure(context) -> None:
    log.error("FINAL FAILURE %s. Later tasks will not run.", describe(context))


with DAG(
    dag_id="weather_air_daily",
    schedule=CronTriggerTimetable("0 6 * * *", timezone="Asia/Kolkata"),
    start_date=pendulum.datetime(2023, 1, 1, tz="Asia/Kolkata"),
    catchup=False,
    max_active_runs=2,
    default_args={
        "on_retry_callback": log_retry,
        "on_failure_callback": log_final_failure,
        "execution_timeout": timedelta(minutes=5),
    },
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
        # Network problems are often temporary. The base wait doubles: 30s, 60s, 120s.
        # Airflow adds extra on top, so each real wait is between 1x and 2x the base.
        retries=3,
        retry_delay=timedelta(seconds=30),
        retry_exponential_backoff=2.0,
        max_retry_delay=timedelta(minutes=10),
    )
    load_raw = BashOperator(
        task_id="load_raw",
        bash_command=f"{PYTHON} -m pipeline.load_raw --date {LOAD_DATE}",
        cwd="/opt/pipeline",
        pool="duckdb",
        retries=1,
        retry_delay=timedelta(seconds=30),
    )
    dbt_build = BashOperator(
        task_id="dbt_build",
        bash_command=(
            f"{DBT} build --project-dir dbt --profiles-dir dbt "
            f"""--vars '{{"load_date": "{LOAD_DATE}"}}'"""
            # Same task and same pool slot: export only if every test passed.
            f" && {PYTHON} -m pipeline.export"
        ),
        cwd="/opt/pipeline",
        pool="duckdb",
        retries=0,  # a failing data test fails the same way every time
        execution_timeout=timedelta(minutes=10),
    )

    resolve_load_date() >> extract >> load_raw >> dbt_build
