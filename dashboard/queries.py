"""Every number on the dashboard comes from these queries on the Parquet file."""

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
    return _query(
        path,
        "SELECT ist_date, pm2_5_mean_ugm3, temperature_mean_c, precipitation_total_mm "
        "FROM read_parquet(?) WHERE ist_date BETWEEN ? AND ? ORDER BY ist_date",
        (start, end),
    )


def monthly(path, start, end):
    """One row per calendar month, averaged over the chosen days."""
    return _query(
        path,
        """
        SELECT
            strftime(ist_date, '%m %b') AS month,
            count(*) AS days,
            avg(pm2_5_mean_ugm3) AS pm2_5_mean_ugm3,
            avg(temperature_mean_c) AS temperature_mean_c,
            -- per day, so a month with missing days is still comparable
            avg(precipitation_total_mm) AS rain_mm_per_day
        FROM read_parquet(?)
        WHERE ist_date BETWEEN ? AND ?
        GROUP BY month
        ORDER BY month
        """,
        (start, end),
    )
