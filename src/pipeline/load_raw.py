"""Load the saved JSON for one IST date into the raw table in DuckDB."""

import argparse
import json
import os
from datetime import date
from pathlib import Path

import duckdb

from pipeline.extract import SOURCES, validate

LOCATION = "bengaluru"

CREATE_TABLE = """
CREATE SCHEMA IF NOT EXISTS raw;
CREATE TABLE IF NOT EXISTS raw.api_responses (
    location  VARCHAR NOT NULL,
    source    VARCHAR NOT NULL,
    ist_date  DATE NOT NULL,
    payload   JSON NOT NULL,
    loaded_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (location, source, ist_date)
);
"""

DELETE_ROW = "DELETE FROM raw.api_responses WHERE location = ? AND source = ? AND ist_date = ?"
INSERT_ROW = (
    "INSERT INTO raw.api_responses (location, source, ist_date, payload) VALUES (?, ?, ?, ?)"
)


def read_files(day: date, raw_dir: Path) -> dict[str, str]:
    """Read and check both files before the database is touched."""
    payloads = {}
    for source in SOURCES:
        text = (raw_dir / source / f"{day.isoformat()}.json").read_text()
        validate(json.loads(text), source, day)
        payloads[source] = text
    return payloads


def replace_rows(connection, day: date, payloads: dict[str, str]) -> None:
    """Replace the rows for one date. Either every change happens or none does."""
    connection.execute("BEGIN TRANSACTION")
    try:
        for source, text in payloads.items():
            key = [LOCATION, source, day]
            connection.execute(DELETE_ROW, key)
            connection.execute(INSERT_ROW, [*key, text])
        connection.execute("COMMIT")
    except Exception:
        connection.execute("ROLLBACK")
        raise


def load(day: date, raw_dir: Path, db_path: Path) -> None:
    payloads = read_files(day, raw_dir)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    with duckdb.connect(str(db_path)) as connection:
        connection.execute(CREATE_TABLE)
        replace_rows(connection, day, payloads)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--date", type=date.fromisoformat, required=True, help="IST date")
    parser.add_argument("--raw-dir", type=Path, default=Path("data/raw"))
    default_db = os.environ.get("DUCKDB_PATH", "data/warehouse.duckdb")
    parser.add_argument("--db-path", type=Path, default=Path(default_db))
    args = parser.parse_args()
    load(args.date, args.raw_dir, args.db_path)
    print(f"loaded {args.date} into {args.db_path}")


if __name__ == "__main__":
    main()
