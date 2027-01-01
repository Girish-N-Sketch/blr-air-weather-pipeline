import shutil
from datetime import date
from pathlib import Path

import duckdb
import pytest

from pipeline import load_raw

DAY = date(2026, 12, 20)
FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture
def raw_dir(tmp_path):
    for source in load_raw.SOURCES:
        folder = tmp_path / "raw" / source
        folder.mkdir(parents=True)
        shutil.copy(FIXTURES / f"{source}_{DAY}.json", folder / f"{DAY}.json")
    return tmp_path / "raw"


@pytest.fixture
def db_path(tmp_path):
    return tmp_path / "test.duckdb"


def rows(db_path):
    query = "SELECT source, ist_date, payload::VARCHAR, loaded_at::VARCHAR FROM raw.api_responses"
    with duckdb.connect(str(db_path)) as connection:
        return connection.execute(query + " ORDER BY source").fetchall()


def test_loading_a_date_twice_keeps_one_row_per_source(raw_dir, db_path):
    load_raw.load(DAY, raw_dir, db_path)
    first = rows(db_path)
    load_raw.load(DAY, raw_dir, db_path)
    second = rows(db_path)
    assert len(first) == len(second) == 2
    assert [r[:3] for r in first] == [r[:3] for r in second]


def test_bad_file_leaves_existing_rows(raw_dir, db_path):
    load_raw.load(DAY, raw_dir, db_path)
    before = rows(db_path)
    (raw_dir / "air_quality" / f"{DAY}.json").write_text("{broken")
    with pytest.raises(ValueError):
        load_raw.load(DAY, raw_dir, db_path)
    assert rows(db_path) == before


def test_failure_after_delete_is_rolled_back(raw_dir, db_path, monkeypatch):
    load_raw.load(DAY, raw_dir, db_path)
    before = rows(db_path)
    # The weather row is replaced, then the air quality insert fails.
    payloads = load_raw.read_files(DAY, raw_dir)
    payloads["air_quality"] = "not json"
    monkeypatch.setattr(load_raw, "read_files", lambda day, folder: payloads)
    with pytest.raises(duckdb.Error):
        load_raw.load(DAY, raw_dir, db_path)
    assert rows(db_path) == before
