"""Every number on the dashboard comes from these queries on the Parquet file."""

import calendar

import duckdb


def _query(path, sql, params=()):
    # An in-memory database: the warehouse file is never opened.
    with duckdb.connect() as connection:
        return connection.execute(sql, [str(path), *params]).df()


def coverage(path):
    return _query(
        path,
        "SELECT min(ist_date) AS first_date, max(ist_date) AS last_date, count(*) AS days "
        "FROM read_parquet(?)",
    ).iloc[0]


def latest_day(path):
    return _query(path, "SELECT * FROM read_parquet(?) ORDER BY ist_date DESC LIMIT 1").iloc[0]


def daily(path, start, end):
    """Chosen days, with a 30-day rolling average of PM2.5."""
    # The average is worked out before filtering, so the first chosen days can
    # use earlier ones. It stays empty until all 30 days of the window exist.
    return _query(
        path,
        """
        SELECT * FROM (
            SELECT
                ist_date,
                pm2_5_mean_ugm3,
                CASE WHEN count(*) OVER last_30_days = 30
                    THEN avg(pm2_5_mean_ugm3) OVER last_30_days
                END AS pm2_5_30_day_avg,
                temperature_mean_c,
                precipitation_total_mm
            FROM read_parquet(?)
            WINDOW last_30_days AS (
                ORDER BY ist_date
                RANGE BETWEEN INTERVAL 29 DAYS PRECEDING AND CURRENT ROW
            )
        )
        WHERE ist_date BETWEEN ? AND ?
        ORDER BY ist_date
        """,
        (start, end),
    )


# A month counts only if every one of its days is among the chosen days.
MONTHS = """
    WITH chosen AS (
        SELECT *, date_trunc('month', ist_date) AS month_start
        FROM read_parquet(?)
        WHERE ist_date BETWEEN ? AND ?
    ),
    complete AS (
        SELECT month_start FROM chosen
        GROUP BY month_start
        HAVING count(*) = day(last_day(month_start))
    )
"""


def monthly(path, start, end):
    """One row per calendar month, averaged over the complete months chosen."""
    return _query(
        path,
        MONTHS
        + """
        SELECT
            strftime(ist_date, '%m %b') AS month,
            count(DISTINCT month_start) AS complete_months,
            avg(pm2_5_mean_ugm3) AS pm2_5_mean_ugm3,
            avg(temperature_mean_c) AS temperature_mean_c,
            avg(precipitation_total_mm) AS rain_mm_per_day
        FROM chosen
        WHERE month_start IN (SELECT month_start FROM complete)
        GROUP BY month
        ORDER BY month
        """,
        (start, end),
    )


def incomplete_months(path, start, end):
    """How many chosen months are left out because some of their days are missing."""
    sql = (
        MONTHS
        + """
        SELECT count(DISTINCT month_start) AS months FROM chosen
        WHERE month_start NOT IN (SELECT month_start FROM complete)
    """
    )
    return int(_query(path, sql, (start, end))["months"].iloc[0])


def finding(months, left_out):
    """One sentence about PM2.5, from the rows that monthly() returns."""
    note = f" Incomplete months left out: {left_out}." if left_out else ""
    if len(months) < 2:
        return "Choose at least two different complete months to compare PM2.5." + note

    def describe(row):
        name = calendar.month_name[int(row["month"][:2])]
        return f"{name} ({row['pm2_5_mean_ugm3']:.1f} µg/m³)"

    highest = months.loc[months["pm2_5_mean_ugm3"].idxmax()]
    lowest = months.loc[months["pm2_5_mean_ugm3"].idxmin()]
    return (
        f"Modelled PM2.5 was highest in {describe(highest)} "
        f"and lowest in {describe(lowest)}." + note
    )
