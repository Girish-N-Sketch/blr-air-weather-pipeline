import os
import subprocess
import sys
from datetime import date
from pathlib import Path

import duckdb
import pytest

from pipeline import load_raw

DAY = date(2026, 12, 20)
ROOT = Path(__file__).parent.parent
FIXTURES = ROOT / "tests" / "fixtures"


def make_database(db_path, weather_file):
    """Load fixtures straight into raw, skipping the loader's own checks."""
    payloads = {
        "weather": (FIXTURES / weather_file).read_text(),
        "air_quality": (FIXTURES / f"air_quality_{DAY}.json").read_text(),
    }
    with duckdb.connect(str(db_path)) as connection:
        connection.execute(load_raw.CREATE_TABLE)
        load_raw.replace_rows(connection, DAY, payloads)


def dbt_build(db_path, tmp_path, time_zone, extra=(), verb="build"):
    command = [str(Path(sys.executable).parent / "dbt"), "--no-use-colors", verb]
    command += ["--project-dir", str(ROOT / "dbt"), "--profiles-dir", str(ROOT / "dbt")]
    command += ["--target-path", str(tmp_path / "target"), "--log-path", str(tmp_path / "logs")]
    command += extra
    env = {**os.environ, "DUCKDB_PATH": str(db_path), "TZ": time_zone}
    return subprocess.run(command, check=False, env=env, capture_output=True, text=True)


@pytest.mark.parametrize("time_zone", ["UTC", "Asia/Kolkata"])
def test_good_data_passes_in_any_time_zone(tmp_path, time_zone):
    db_path = tmp_path / "test.duckdb"
    make_database(db_path, f"weather_{DAY}.json")
    result = dbt_build(db_path, tmp_path, time_zone)
    assert result.returncode == 0, result.stdout


def test_duplicate_hour_fails_the_24_hour_test(tmp_path):
    db_path = tmp_path / "test.duckdb"
    make_database(db_path, "bad_weather_duplicate_hour.json")
    result = dbt_build(db_path, tmp_path, "UTC")
    assert result.returncode != 0
    assert "in test has_24_unique_hours_stg_weather_hourly_" in result.stdout
