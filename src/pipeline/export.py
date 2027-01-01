"""Export the daily summary to a Parquet file for the dashboard."""

import argparse
import os
from pathlib import Path

import duckdb


def export(db_path: Path, out_path: Path) -> int:
    """Write mart_daily_summary to out_path and return the number of rows."""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    temporary = out_path.with_suffix(f".{os.getpid()}.tmp")
    with duckdb.connect(str(db_path), read_only=True) as connection:
        rows = connection.execute("SELECT count(*) FROM mart_daily_summary").fetchone()[0]
        if rows == 0:
            raise ValueError("mart_daily_summary is empty; keeping the old export")
        # COPY cannot take the file name as a parameter, so quotes are doubled by hand.
        target = str(temporary).replace("'", "''")
        connection.execute(
            "COPY (SELECT * FROM mart_daily_summary ORDER BY location_key, ist_date) "
            f"TO '{target}' (FORMAT parquet)"
        )
    temporary.replace(out_path)  # the dashboard sees the old file or the new one
    return rows


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    default_db = os.environ.get("DUCKDB_PATH", "data/warehouse.duckdb")
    parser.add_argument("--db-path", type=Path, default=Path(default_db))
    parser.add_argument("--out", type=Path, default=Path("data/export/daily_summary.parquet"))
    args = parser.parse_args()
    rows = export(args.db_path, args.out)
    print(f"exported {rows} rows to {args.out}")


if __name__ == "__main__":
    main()
