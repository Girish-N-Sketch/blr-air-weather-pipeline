"""The rolling average and the finding, on small made-up summaries."""

from datetime import date, timedelta

import duckdb
import pytest
import queries

START = date(2025, 1, 1)


def summary(tmp_path, values):
    """A Parquet file with one row per (date, PM2.5 value)."""
    path = tmp_path / "summary.parquet"
    with duckdb.connect() as connection:
        connection.execute(
            "CREATE TABLE s (ist_date DATE, pm2_5_mean_ugm3 DOUBLE, "
            "temperature_mean_c DOUBLE, precipitation_total_mm DOUBLE)"
        )
        connection.executemany("INSERT INTO s VALUES (?, ?, 20, 0)", list(values.items()))
        connection.execute(f"COPY s TO '{path}' (FORMAT parquet)")
    return path


def days(first, count, value):
    return {first + timedelta(days=i): value for i in range(count)}


def test_rolling_average_needs_30_days(tmp_path):
    values = {START + timedelta(days=i): i + 1 for i in range(40)}  # 1, 2, ... 40
    path = summary(tmp_path, values)
    average = queries.daily(path, START, date(2025, 2, 9))["pm2_5_30_day_avg"]
    assert average[:29].isna().all()
    assert average[29] == pytest.approx(15.5)  # mean of 1..30
    assert average[30] == pytest.approx(16.5)  # mean of 2..31


def test_rolling_average_uses_days_before_the_chosen_start(tmp_path):
    path = summary(tmp_path, {START + timedelta(days=i): i + 1 for i in range(40)})
    first = queries.daily(path, date(2025, 2, 5), date(2025, 2, 9)).iloc[0]
    assert first["pm2_5_30_day_avg"] == pytest.approx(21.5)  # mean of 7..36


def test_rolling_average_is_empty_when_a_day_is_missing(tmp_path):
    values = days(START, 40, 10)
    del values[date(2025, 1, 20)]
    average = queries.daily(summary(tmp_path, values), START, date(2025, 2, 9))
    assert average["pm2_5_30_day_avg"].isna().all()


@pytest.fixture
def three_months(tmp_path):
    """January and February are complete; March has only 5 very high days."""
    values = days(START, 31, 40) | days(date(2025, 2, 1), 28, 10)
    return summary(tmp_path, values | days(date(2025, 3, 1), 5, 999))


def finding(path, start, end):
    months = queries.monthly(path, start, end)
    return queries.finding(months, queries.incomplete_months(path, start, end))


def test_finding_ignores_incomplete_months(three_months):
    assert finding(three_months, START, date(2025, 3, 5)) == (
        "Modelled PM2.5 was highest in January (40.0 µg/m³) and lowest in "
        "February (10.0 µg/m³). Incomplete months left out: 1."
    )


def test_finding_says_when_there_is_nothing_to_compare(three_months):
    assert finding(three_months, date(2025, 1, 2), date(2025, 2, 28)) == (
        "Choose at least two different complete months to compare PM2.5. "
        "Incomplete months left out: 1."
    )


def test_no_complete_month_gives_no_rows(three_months):
    assert queries.monthly(three_months, date(2025, 3, 1), date(2025, 3, 5)).empty
