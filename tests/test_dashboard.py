"""The summary, the export and the dashboard, checked against SQL on the fact table."""

import json

import duckdb
import pytest
from streamlit.testing.v1 import AppTest
from test_dbt_marts import NEWER, build, load, query
from test_dbt_staging import DAY, ROOT, dbt_build

from pipeline.export import export

LATEST_FROM_FACT = """
    SELECT avg(pm2_5_ugm3), avg(temperature_c), sum(precipitation_mm), max(us_aqi)
    FROM fact_hourly_conditions
    WHERE date_key = (SELECT max(date_key) FROM fact_hourly_conditions)
"""


def open_dashboard():
    app = AppTest.from_file(str(ROOT / "dashboard" / "app.py"), default_timeout=30).run()
    assert not app.exception
    return app


def assert_matches_fact(app, db_path):
    pm2_5, temperature, rain, aqi = query(db_path, LATEST_FROM_FACT)[0]
    shown = [metric.value for metric in app.metric]
    assert shown == [f"{pm2_5:.1f}", f"{temperature:.1f}", f"{rain:.1f}", str(aqi)]


@pytest.fixture
def warehouse(tmp_path, monkeypatch):
    """One built and exported day, with the dashboard pointed at it."""
    db_path = tmp_path / "test.duckdb"
    load(db_path, DAY)
    result = build(db_path, tmp_path)
    assert result.returncode == 0, result.stdout
    parquet = tmp_path / "daily_summary.parquet"
    assert export(db_path, parquet) == 1
    monkeypatch.setenv("PARQUET_PATH", str(parquet))
    return db_path, parquet


def test_dashboard_numbers_match_the_fact_table(warehouse):
    db_path, _ = warehouse
    app = open_dashboard()
    assert_matches_fact(app, db_path)
    assert app.subheader[0].value == "Latest loaded date: 20 December 2026"


def test_load_and_export_succeed_while_the_dashboard_is_open(warehouse, tmp_path):
    db_path, parquet = warehouse
    app = open_dashboard()
    load(db_path, NEWER)
    assert build(db_path, tmp_path, NEWER).returncode == 0
    assert export(db_path, parquet) == 2
    app.run()  # what a page refresh does
    assert app.subheader[0].value == "Latest loaded date: 21 December 2026"
    assert_matches_fact(app, db_path)


def test_failed_export_keeps_the_old_file(warehouse):
    db_path, parquet = warehouse
    before = parquet.read_bytes()
    with duckdb.connect(str(db_path)) as connection:
        connection.execute("DELETE FROM mart_daily_summary")
    with pytest.raises(ValueError):
        export(db_path, parquet)
    assert parquet.read_bytes() == before


@pytest.mark.parametrize(
    ("change", "failing_test"),
    [
        ("UPDATE mart_daily_summary SET precipitation_total_mm = 999", "matches_fact"),
        ("UPDATE mart_daily_summary SET hour_count = 23", "accepted_values_mart"),
        ("INSERT INTO mart_daily_summary SELECT * FROM mart_daily_summary", "unique_combination"),
    ],
)
def test_summary_tests_catch_bad_rows(warehouse, tmp_path, change, failing_test):
    db_path, _ = warehouse
    with duckdb.connect(str(db_path)) as connection:
        connection.execute(change)
    # "test" checks the tables as they are; "build" would rebuild them first.
    result = dbt_build(db_path, tmp_path, "UTC", ["--select", "mart_daily_summary"], verb="test")
    failures = [line for line in result.stdout.splitlines() if "FAIL" in line]
    assert any(failing_test in line for line in failures), json.dumps(failures)
