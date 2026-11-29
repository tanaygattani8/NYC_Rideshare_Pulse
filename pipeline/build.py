"""Rebuild the whole warehouse from NYC TLC's published files, one month at a time, in one run.

Nothing survives between runs: each run starts from an empty local DuckDB file and recomputes
every month from 2022-01 to the newest month TLC has published. Per month:
  1. load that month's trips straight from TLC's URL into bronze.fhvhv_raw (no download step)
  2. dbt build for that month: stg_trips view -> gold tables, then their tests (a failure stops the run)
Then export gold to parquet for the dashboard.

Usage (repo root):
  .venv/Scripts/python.exe pipeline/build.py                       # everything, from TLC
  .venv/Scripts/python.exe pipeline/build.py --fixture --target ci # the small offline CI fixture
  .venv/Scripts/python.exe pipeline/build.py --fixture --target ci --stage-only 2025-01
"""
import argparse
import json
import sys
import urllib.error
import urllib.request
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import duckdb
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
FIXTURE_DIR = ROOT / "dbt" / "fixtures"
START = date(2022, 1, 1)
URL = "https://d37ci6vzurychx.cloudfront.net/trip-data/fhvhv_tripdata_{:%Y-%m}.parquet"
FIXTURE_MONTHS = [date(2024, 12, 1), date(2025, 1, 1)]
# The columns stg_trips reads. Everything else in TLC's files is left on their server.
TRIP_COLUMNS = [
    "hvfhs_license_num", "dispatching_base_num", "request_datetime", "on_scene_datetime",
    "pickup_datetime", "dropoff_datetime", "PULocationID", "DOLocationID", "trip_miles",
    "trip_time", "base_passenger_fare", "tolls", "bcf", "sales_tax", "congestion_surcharge",
    "airport_fee", "cbd_congestion_fee", "tips", "driver_pay", "shared_request_flag",
    "shared_match_flag", "wav_match_flag",
]
# Columns some months lack (cbd_congestion_fee starts 2025-01): loaded as NULL, and stg_trips
# turns that NULL into 0 because the fee did not exist yet.
LATE_COLUMNS = {"cbd_congestion_fee": "DOUBLE"}
LAT, LON = 40.7829, -73.9654  # Central Park, NYC's reference weather station
WEATHER_VARS = ["temperature_2m", "precipitation", "rain", "snowfall", "wind_speed_10m", "weather_code"]


def add_months(d: date, n: int) -> date:
    y, m = divmod(d.year * 12 + d.month - 1 + n, 12)
    return date(y, m + 1, 1)


def month_source(month: date, fixture: bool) -> str:
    if fixture:
        return (FIXTURE_DIR / f"fhvhv_{month:%Y-%m}.parquet").as_posix()
    return URL.format(month)


def latest_published() -> date:
    """Newest month TLC has published (it answers 403 for months it hasn't)."""
    month = date.today().replace(day=1)
    while True:
        try:
            urllib.request.urlopen(urllib.request.Request(URL.format(month), method="HEAD"), timeout=30)
            return month
        except urllib.error.HTTPError:
            month = add_months(month, -1)


def db_path(target: str) -> Path:
    return ROOT / "data" / ("ci.duckdb" if target == "ci" else "warehouse.duckdb")


def load_month(path: Path, month: date, fixture: bool) -> tuple[int, int]:
    """Replace bronze.fhvhv_raw with one month of trips. Returns (trips in the month, strays):
    strays are trips the file dates outside its own month; gold leaves them out."""
    src = month_source(month, fixture)
    con = duckdb.connect(str(path))  # closed before dbt runs: DuckDB allows one writer per file
    try:
        # Read the file's own footer first: a missing month fails here, before anything changes.
        expected = con.execute(f"select sum(num_rows) from parquet_file_metadata('{src}')").fetchone()[0]
        present = {name for (name,) in con.execute(f"select name from parquet_schema('{src}')").fetchall()}
        cols = ", ".join(c if c in present else f"cast(null as {LATE_COLUMNS[c]}) as {c}" for c in TRIP_COLUMNS)
        con.execute("create schema if not exists bronze")
        con.execute(f"create or replace table bronze.fhvhv_raw as select {cols} from read_parquet('{src}')")
        loaded, strays = con.execute(f"""
            select count(*), count(*) filter (where pickup_datetime < date '{month}'
                                                 or pickup_datetime >= date '{add_months(month, 1)}')
            from bronze.fhvhv_raw""").fetchone()
    finally:
        con.close()
    if loaded != expected:
        raise RuntimeError(f"{month:%Y-%m}: loaded {loaded:,} rows but the file says {expected:,}")
    return loaded - strays, strays


def fetch_weather(start: date, end: date) -> pd.DataFrame:
    # timezone=GMT on purpose: with a named zone, Open-Meteo applies ONE fixed offset to the
    # whole response, mislabeling every hour on the other side of a DST change. dim_weather
    # converts UTC to NYC wall-clock with real DST rules.
    url = ("https://archive-api.open-meteo.com/v1/archive"
           f"?latitude={LAT}&longitude={LON}&start_date={start}&end_date={end}"
           f"&hourly={','.join(WEATHER_VARS)}&timezone=GMT")
    with urllib.request.urlopen(url, timeout=120) as resp:
        hourly = json.load(resp)["hourly"]
    df = pd.DataFrame({"hour_utc": pd.to_datetime(hourly["time"], utc=True),
                       **{v: hourly[v] for v in WEATHER_VARS}})
    return df[df.temperature_2m.notna()].reset_index(drop=True)  # drop hours not observed yet


def load_weather(path: Path, start: date, end: date, fixture: bool) -> int:
    """Replace bronze.weather_hourly (UTC hours) from Open-Meteo, or from the fixture file."""
    con = duckdb.connect(str(path))
    try:
        con.execute("create schema if not exists bronze")
        if fixture:
            con.execute(f"create or replace table bronze.weather_hourly as "
                        f"select * from read_parquet('{(FIXTURE_DIR / 'weather_hourly.parquet').as_posix()}')")
        else:
            weather = fetch_weather(start, end)  # noqa: F841 (read by the SQL below)
            con.execute("create or replace table bronze.weather_hourly as select * from weather")
        return con.execute("select count(*) from bronze.weather_hourly").fetchone()[0]
    finally:
        con.close()


def main(argv=None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--fixture", action="store_true", help="use the offline CI fixture instead of TLC")
    parser.add_argument("--target", choices=["prod", "ci"], default="prod")
    parser.add_argument("--stage-only", metavar="YYYY-MM", help="load weather + this one month, run no dbt")
    args = parser.parse_args(argv)

    path = db_path(args.target)
    path.parent.mkdir(parents=True, exist_ok=True)
    yesterday = datetime.now(timezone.utc).date() - timedelta(days=1)
    hours = load_weather(path, START, yesterday, args.fixture)
    print(f"weather: {hours:,} hours")
    if args.stage_only:
        month = date.fromisoformat(f"{args.stage_only}-01")
        trips, strays = load_month(path, month, args.fixture)
        print(f"{month:%Y-%m}: {trips:,} trips staged ({strays:,} strays)")
        return 0
    sys.exit("the full month loop arrives with gold (plan Task 4)")


if __name__ == "__main__":
    sys.exit(main())
