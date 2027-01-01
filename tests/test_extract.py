import json
import logging
from datetime import UTC, date, datetime
from pathlib import Path

import pytest
import requests

from pipeline import extract

DAY = date(2026, 12, 20)
FIXTURES = Path(__file__).parent / "fixtures"


def load(source):
    return json.loads((FIXTURES / f"{source}_2026-12-20.json").read_text())


def test_target_date_changes_at_ist_midnight_not_utc_midnight():
    # 18:30 UTC on 31 December is 00:00 IST on 1 January.
    just_before = datetime(2026, 12, 31, 18, 29, tzinfo=UTC)
    midnight_ist = datetime(2026, 12, 31, 18, 30, tzinfo=UTC)
    assert extract.target_date(just_before) == date(2026, 12, 25)
    assert extract.target_date(midnight_ist) == date(2026, 12, 26)


def test_target_date_rejects_time_without_zone():
    with pytest.raises(ValueError):
        extract.target_date(datetime(2027, 1, 1, 0, 0))


def test_explicit_date_wins_over_run_time():
    run_time = datetime(2027, 1, 1, 0, 30, tzinfo=UTC)
    assert extract.load_date_for(run_time, "2023-01-01") == date(2023, 1, 1)
    assert extract.load_date_for(run_time) == date(2026, 12, 26)
    assert extract.load_date_for(run_time, "") == date(2026, 12, 26)


def test_invalid_explicit_date_is_rejected():
    with pytest.raises(ValueError):
        extract.load_date_for(datetime(2027, 1, 1, tzinfo=UTC), "yesterday")


def test_ist_day_starts_and_ends_at_half_past_in_utc():
    hours = extract.ist_hours(DAY)
    assert len(hours) == 24
    assert datetime.fromtimestamp(hours[0], UTC) == datetime(2026, 12, 19, 18, 30, tzinfo=UTC)
    assert datetime.fromtimestamp(hours[-1], UTC) == datetime(2026, 12, 20, 17, 30, tzinfo=UTC)


@pytest.mark.parametrize("source", extract.SOURCES)
def test_real_response_is_a_complete_ist_day(source):
    extract.validate(load(source), source, DAY)


def test_utc_day_is_rejected():
    payload = load("weather")
    payload["hourly"]["time"] = [t + 19800 for t in payload["hourly"]["time"]]  # +05:30
    with pytest.raises(ValueError, match="IST hours"):
        extract.validate(payload, "weather", DAY)


def test_missing_value_is_rejected():
    payload = load("air_quality")
    payload["hourly"]["pm2_5"][3] = None
    with pytest.raises(ValueError, match="pm2_5"):
        extract.validate(payload, "air_quality", DAY)


def test_request_asks_for_ist_day_and_unix_time(monkeypatch):
    sent = {}

    class FakeResponse:
        def raise_for_status(self):
            pass

        def json(self):
            return {}

    def fake_get(url, params, timeout):
        sent.update(params)
        return FakeResponse()

    monkeypatch.setattr(extract.requests, "get", fake_get)
    extract.fetch("weather", DAY)
    assert sent["timezone"] == "Asia/Kolkata"
    assert sent["timeformat"] == "unixtime"
    assert sent["start_date"] == sent["end_date"] == "2026-12-20"


def test_request_has_connect_and_read_timeouts(monkeypatch):
    seen = {}

    def fake_get(url, params, timeout):
        seen["timeout"] = timeout
        raise requests.ConnectTimeout("too slow")

    monkeypatch.setattr(extract.requests, "get", fake_get)
    with pytest.raises(requests.ConnectTimeout):
        extract.fetch("weather", DAY)
    assert seen["timeout"] == (5, 30)


def test_failure_is_logged_and_raised(monkeypatch, tmp_path, caplog):
    def unreachable(source, day):
        raise requests.ConnectionError("no such host")

    monkeypatch.setattr(extract, "fetch", unreachable)
    with caplog.at_level(logging.ERROR), pytest.raises(requests.ConnectionError):
        extract.extract(DAY, tmp_path)
    assert "extract failed: source=weather date=2026-12-20" in caplog.text
    assert list(tmp_path.rglob("*.json")) == []
