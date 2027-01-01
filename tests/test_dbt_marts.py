import json
from datetime import date, timedelta

import duckdb
import pytest
from test_dbt_staging import DAY, FIXTURES, dbt_build

from pipeline import load_raw

OLDER = DAY - timedelta(days=30)
NEWER = DAY + timedelta(days=1)


def payload(source, day):
    """The fixture for DAY with its timestamps moved to another day."""
    data = json.loads((FIXTURES / f"{source}_{DAY}.json").read_text())
    shift = (day - DAY).days * 86400
    data["hourly"]["time"] = [t + shift for t in data["hourly"]["time"]]
    return data


def load(db_path, day, payloads=None):
    payloads = payloads or {source: payload(source, day) for source in load_raw.SOURCES}
    with duckdb.connect(str(db_path)) as connection:
        connection.execute(load_raw.CREATE_TABLE)
        texts = {source: json.dumps(data) for source, data in payloads.items()}
        load_raw.replace_rows(connection, day, texts)


def query(db_path, sql):
    with duckdb.connect(str(db_path)) as connection:
        return connection.execute(sql).fetchall()


def fact(db_path):
    """Every fact row except the time it was written."""
    return query(
        db_path,
        "SELECT * EXCLUDE (transformed_at) FROM fact_hourly_conditions ORDER BY observed_at_ist",
    )


def written_at(db_path):
    rows = query(
        db_path,
        "SELECT date_key, max(transformed_at)::VARCHAR FROM fact_hourly_conditions GROUP BY 1",
    )
    return dict(rows)


def key(day):
    return int(day.strftime("%Y%m%d"))


def build(db_path, tmp_path, load_date: date | None = None, full_refresh=False):
    extra = []
    if load_date:
        extra += ["--vars", json.dumps({"load_date": load_date.isoformat()})]
    if full_refresh:
        extra += ["--full-refresh"]
    return dbt_build(db_path, tmp_path, "UTC", extra)


@pytest.fixture
def db_path(tmp_path):
    """A warehouse that already holds one built day."""
    path = tmp_path / "test.duckdb"
    load(path, DAY)
    result = build(path, tmp_path)
    assert result.returncode == 0, result.stdout
    return path


def test_normal_run_adds_only_the_load_date(db_path, tmp_path):
    before = written_at(db_path)
    load(db_path, NEWER)
    assert build(db_path, tmp_path, NEWER).returncode == 0
    assert len(fact(db_path)) == 48
    assert written_at(db_path)[key(DAY)] == before[key(DAY)]  # old day not rewritten


def test_rerun_and_full_refresh_give_the_same_rows(db_path, tmp_path):
    load(db_path, NEWER)
    assert build(db_path, tmp_path, NEWER).returncode == 0
    first = fact(db_path)
    assert build(db_path, tmp_path, NEWER).returncode == 0
    assert fact(db_path) == first
    assert build(db_path, tmp_path, full_refresh=True).returncode == 0
    assert fact(db_path) == first


def test_older_date_loaded_after_newer_one(db_path, tmp_path):
    load(db_path, OLDER)
    assert build(db_path, tmp_path, OLDER).returncode == 0
    assert set(written_at(db_path)) == {key(OLDER), key(DAY)}
    assert len(fact(db_path)) == 48


def test_incremental_run_without_load_date_fails(db_path, tmp_path):
    result = build(db_path, tmp_path)
    assert result.returncode != 0
    assert "load_date" in result.stdout


def test_load_date_that_was_never_loaded_fails(db_path, tmp_path):
    result = build(db_path, tmp_path, NEWER)
    assert "in test load_date_is_complete" in result.stdout


def test_source_missing_for_a_date_stops_before_the_fact(db_path, tmp_path):
    before = fact(db_path)
    load(db_path, NEWER, {"weather": payload("weather", NEWER)})  # no air quality
    result = build(db_path, tmp_path, NEWER)
    assert result.returncode != 0
    assert "in test both_sources_present" in result.stdout
    assert fact(db_path) == before


def test_source_missing_one_hour_stops_before_the_fact(db_path, tmp_path):
    before = fact(db_path)
    air = payload("air_quality", NEWER)
    for values in air["hourly"].values():
        del values[5]
    load(db_path, NEWER, {"weather": payload("weather", NEWER), "air_quality": air})
    result = build(db_path, tmp_path, NEWER)
    assert "in test has_24_unique_hours_stg_air_quality_hourly_" in result.stdout
    assert fact(db_path) == before


def test_unknown_weather_code_stops_before_the_fact(db_path, tmp_path):
    before = fact(db_path)
    weather = payload("weather", NEWER)
    weather["hourly"]["weather_code"][0] = 42  # not in dim_weather_code
    load(db_path, NEWER, {"weather": weather, "air_quality": payload("air_quality", NEWER)})
    result = build(db_path, tmp_path, NEWER)
    assert result.returncode != 0
    assert "in test relationships_stg_weather_hourly_weather_code" in result.stdout
    assert fact(db_path) == before
