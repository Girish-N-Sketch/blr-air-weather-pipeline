"""Download one IST calendar day of Bengaluru weather and air quality."""

import argparse
import json
import logging
import os
from datetime import date, datetime, time, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import requests

IST = ZoneInfo("Asia/Kolkata")
LATITUDE = 12.9716
LONGITUDE = 77.5946
DELAY_DAYS = 6
REQUEST_TIMEOUT = (5, 30)  # seconds to connect, then to wait for data
log = logging.getLogger(__name__)

SOURCES = {
    "weather": {
        "url": "https://archive-api.open-meteo.com/v1/archive",
        "variables": [
            "temperature_2m",
            "relative_humidity_2m",
            "precipitation",
            "wind_speed_10m",
            "weather_code",
        ],
    },
    "air_quality": {
        "url": "https://air-quality-api.open-meteo.com/v1/air-quality",
        "variables": ["pm2_5", "pm10", "us_aqi"],
    },
}


def target_date(run_time: datetime) -> date:
    """Return the IST date that a run at `run_time` should load."""
    if run_time.tzinfo is None:
        raise ValueError("run_time must include a time zone")
    return run_time.astimezone(IST).date() - timedelta(days=DELAY_DAYS)


def load_date_for(run_time: datetime, explicit: str | None = None) -> date:
    """Use the explicit date if one was given, otherwise derive it from the run time."""
    if explicit:
        return date.fromisoformat(explicit)
    return target_date(run_time)


def ist_hours(day: date) -> list[int]:
    """Return the 24 Unix timestamps for 00:00 to 23:00 IST on `day`."""
    midnight = datetime.combine(day, time.min, tzinfo=IST)
    return [int((midnight + timedelta(hours=h)).timestamp()) for h in range(24)]


def fetch(source: str, day: date) -> dict:
    """Call one API for one IST day and return the JSON response."""
    config = SOURCES[source]
    params = {
        "latitude": LATITUDE,
        "longitude": LONGITUDE,
        "start_date": day.isoformat(),
        "end_date": day.isoformat(),
        "hourly": ",".join(config["variables"]),
        "timezone": "Asia/Kolkata",  # day boundaries are IST
        "timeformat": "unixtime",  # timestamps are unambiguous instants
    }
    response = requests.get(config["url"], params=params, timeout=REQUEST_TIMEOUT)
    response.raise_for_status()
    return response.json()


def validate(payload: dict, source: str, day: date) -> None:
    """Raise ValueError unless the response holds a complete IST day."""
    hourly = payload["hourly"]
    if hourly["time"] != ist_hours(day):
        raise ValueError(f"{source} {day}: timestamps are not the 24 IST hours")
    for name in SOURCES[source]["variables"]:
        values = hourly[name]
        if len(values) != 24 or None in values:
            raise ValueError(f"{source} {day}: {name} has missing values")


def save(payload: dict, source: str, day: date, raw_dir: Path) -> Path:
    """Write the response to <raw_dir>/<source>/<day>.json, replacing any old file."""
    path = raw_dir / source / f"{day.isoformat()}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(f".{os.getpid()}.tmp")  # unique per process
    temporary.write_text(json.dumps(payload))
    temporary.replace(path)  # a crash cannot leave a half-written .json file
    return path


def extract(day: date, raw_dir: Path) -> list[Path]:
    """Fetch, check and save both sources for one day."""
    paths = []
    for source in SOURCES:
        url = SOURCES[source]["url"]
        log.info("fetching source=%s date=%s url=%s", source, day, url)
        try:
            payload = fetch(source, day)
            validate(payload, source, day)
        except (requests.RequestException, ValueError, KeyError) as error:
            log.error("extract failed: source=%s date=%s url=%s error=%r", source, day, url, error)
            raise  # a non-zero exit tells Airflow the task failed
        paths.append(save(payload, source, day, raw_dir))
    return paths


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--date", type=date.fromisoformat, help="IST date, YYYY-MM-DD")
    parser.add_argument("--raw-dir", type=Path, default=Path("data/raw"))
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    day = args.date or target_date(datetime.now(IST))
    for path in extract(day, args.raw_dir):
        print(f"saved {path}")


if __name__ == "__main__":
    main()
