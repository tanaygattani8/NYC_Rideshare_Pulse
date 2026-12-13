"""Rebuild the whole warehouse from NYC TLC's published files, one month at a time, in one run.

Nothing survives between runs: each run starts from an empty local DuckDB file and recomputes
every month from 2022-01 to the newest month TLC has published. Per month:
  1. download TLC's file, load it into bronze.fhvhv_raw, delete it
  2. dbt build for that month: stg_trips view -> gold tables, then their tests (a failure stops the run)
Then export gold to parquet for the dashboard.

Usage (repo root):
  .venv/Scripts/python.exe pipeline/build.py                       # everything, from TLC
  .venv/Scripts/python.exe pipeline/build.py --fixture --target ci # the small offline CI fixture
  .venv/Scripts/python.exe pipeline/build.py --fixture --target ci --stage-only 2025-01
"""
import argparse
import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import duckdb
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
FIXTURE_DIR = ROOT / "dbt" / "fixtures"
EXPORT_DIR = ROOT / "dashboard" / "data"
# dbt is installed next to the Python running this script (venv Scripts/ on Windows, bin/ on Linux).
DBT = Path(sys.executable).with_name("dbt.exe" if os.name == "nt" else "dbt")
DIMENSIONS = ["taxi_zone_lookup", "dim_zone", "dim_date", "dim_weather"]
# Built once, before any month is loaded. buildable: tests whose parents are selected or are
# upstream of them, so the weather-gap test (reads the weather source) runs here, while the
# stg_trips tests (they need a loaded month) wait for the month loop. cautious would skip both.
DIMENSION_BUILD = ["build", "--select", *DIMENSIONS, "--indirect-selection", "buildable"]
GOLD = ["agg_hourly_demand", "agg_zone_daily", "agg_trip_distributions", "agg_borough_flows",
        "agg_daily_metrics", "agg_take_rate_monthly", "agg_demand_profile"]
START = date(2022, 1, 1)
URL = "https://d37ci6vzurychx.cloudfront.net/trip-data/fhvhv_tripdata_{:%Y-%m}.parquet"
PAGES_URL = "https://tanaygattani8.github.io/NYC_Rideshare_Pulse/"  # the live site (GitHub Pages)
FIXTURE_MONTHS = [date(2024, 12, 1), date(2025, 1, 1)]
# The columns stg_trips reads, each with ONE declared type. TLC's own types drift (zone IDs are
# 64-bit until 2023-01, 32-bit after); casting on load makes every month identical to dbt.
# Everything else in TLC's files is left on their server.
TRIP_SCHEMA = {
    "hvfhs_license_num": "VARCHAR", "dispatching_base_num": "VARCHAR",
    "request_datetime": "TIMESTAMP", "on_scene_datetime": "TIMESTAMP",
    "pickup_datetime": "TIMESTAMP", "dropoff_datetime": "TIMESTAMP",
    "PULocationID": "INTEGER", "DOLocationID": "INTEGER",   # zone IDs 1-265: 32 bits is lossless
    "trip_miles": "DOUBLE", "trip_time": "BIGINT", "base_passenger_fare": "DOUBLE",
    "tolls": "DOUBLE", "bcf": "DOUBLE", "sales_tax": "DOUBLE", "congestion_surcharge": "DOUBLE",
    "airport_fee": "DOUBLE", "cbd_congestion_fee": "DOUBLE", "tips": "DOUBLE", "driver_pay": "DOUBLE",
    "shared_request_flag": "VARCHAR", "shared_match_flag": "VARCHAR", "wav_match_flag": "VARCHAR",
}
TRIP_COLUMNS = list(TRIP_SCHEMA)
# Columns some months lack (cbd_congestion_fee starts 2025-01): loaded as NULL, and stg_trips
# turns that NULL into 0 because the fee did not exist yet. Any other missing column is an error.
LATE_COLUMNS = {"cbd_congestion_fee"}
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
    """Newest month TLC has published (it answers 403 for months it hasn't).

    Only 403/404 mean "not published"; any other error is raised, so a flaky moment at TLC
    stops the run instead of publishing a site one month short.
    """
    month = date.today().replace(day=1)
    while month >= START:
        try:
            urllib.request.urlopen(urllib.request.Request(URL.format(month), method="HEAD"), timeout=30)
            return month
        except urllib.error.HTTPError as e:
            if e.code not in (403, 404):
                raise
            month = add_months(month, -1)
    raise RuntimeError(f"TLC has no month published since {START:%Y-%m}: is {URL} still right?")


def published_latest(url: str = PAGES_URL) -> date | None:
    """Newest month the live site was built with (its data/latest.json); None if unreachable."""
    try:
        with urllib.request.urlopen(url.rstrip("/") + "/data/latest.json", timeout=30) as resp:
            return date.fromisoformat(json.load(resp)["latest_month"] + "-01")
    except Exception:  # not published yet, offline, or malformed: treat as "nothing published"
        return None


def should_build(published: date | None, tlc: date) -> bool:
    return published is None or published < tlc


def db_path(target: str) -> Path:
    return ROOT / "data" / ("ci.duckdb" if target == "ci" else "warehouse.duckdb")


def load_month(path: Path, month: date, fixture: bool) -> tuple[int, int]:
    """Replace bronze.fhvhv_raw with one month of trips. Returns (trips in the month, strays):
    strays are trips the file dates outside its own month; gold leaves them out."""
    src = month_source(month, fixture)
    download = None if fixture else path.parent / "tlc_month.parquet"
    if download:
        # One plain download per file. DuckDB can read the URL itself, but its many partial reads
        # get a GitHub runner cut off (403) after ~31 months. curl checks the download is complete
        # and retries any error after 1, 2, 4 ... 32 s.
        subprocess.run(["curl", "--fail", "--silent", "--show-error", "--location", "--retry", "6",
                        "--retry-all-errors", "--output", str(download), src], check=True)
        src = download.as_posix()
    con = duckdb.connect(str(path))  # closed before dbt runs: DuckDB allows one writer per file
    try:
        # Read the file's own footer first: a missing month fails here, before anything changes.
        expected = con.execute(f"select sum(num_rows) from parquet_file_metadata('{src}')").fetchone()[0]
        present = {name for (name,) in con.execute(f"select name from parquet_schema('{src}')").fetchall()}
        missing = set(TRIP_SCHEMA) - present - LATE_COLUMNS
        if missing:
            raise RuntimeError(f"{month:%Y-%m}: TLC file lacks expected columns {sorted(missing)}")
        cols = ", ".join(f"cast({c if c in present else 'null'} as {t}) as {c}" for c, t in TRIP_SCHEMA.items())
        con.execute("create schema if not exists bronze")
        con.execute(f"create or replace table bronze.fhvhv_raw as select {cols} from read_parquet('{src}')")
        loaded, strays = con.execute(f"""
            select count(*), count(*) filter (where pickup_datetime < date '{month}'
                                                 or pickup_datetime >= date '{add_months(month, 1)}')
            from bronze.fhvhv_raw""").fetchone()
    finally:
        con.close()
        if download:
            download.unlink()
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


def dbt(target: str, *args: str) -> None:
    result = subprocess.run([str(DBT), "--no-use-colors", *args, "--target", target],
                            cwd=ROOT / "dbt", capture_output=True, text=True, encoding="utf-8",
                            env={**os.environ, "PYTHONIOENCODING": "utf-8"})
    if result.returncode != 0:
        print(result.stdout[-4000:])
        raise RuntimeError(f"dbt {' '.join(args[:3])} failed")


def dbt_build(month: date, target: str) -> None:
    """Gold for one month (replacing that month), then every test that touches it."""
    dbt(target, "build", "--select", "stg_trips+", "--vars", json.dumps({"month": f"{month}"}))


def export_gold(path: Path, out_dir: Path, latest: date) -> list[Path]:
    """Gold tables and views -> parquet for the dashboard, plus latest.json for the daily check."""
    out_dir.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(str(path), read_only=True)
    try:
        files = []
        for name in GOLD:
            out = out_dir / f"{name}.parquet"
            con.execute(f"copy (select * from gold.{name}) to '{out.as_posix()}' (format parquet)")
            files.append(out)
    finally:
        con.close()
    meta = out_dir / "latest.json"
    meta.write_text(json.dumps({"latest_month": f"{latest:%Y-%m}",
                                "built_utc": datetime.now(timezone.utc).isoformat(timespec="seconds")}))
    return files + [meta]


def main(argv=None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--fixture", action="store_true", help="use the offline CI fixture instead of TLC")
    parser.add_argument("--target", choices=["prod", "ci"], default="prod")
    parser.add_argument("--stage-only", metavar="YYYY-MM", help="load weather + this one month, run no dbt")
    parser.add_argument("--from", dest="first", metavar="YYYY-MM", help="first month (default 2022-01)")
    parser.add_argument("--to", dest="last", metavar="YYYY-MM", help="last month (default: newest on TLC)")
    parser.add_argument("--check", action="store_true",
                        help="only decide whether a build is needed; writes build=true|false to $GITHUB_OUTPUT")
    args = parser.parse_args(argv)

    if args.check:
        published, tlc = published_latest(), latest_published()
        decision = should_build(published, tlc)
        print(f"published {published or 'nothing'} | TLC newest {tlc:%Y-%m} | build={str(decision).lower()}")
        if os.environ.get("GITHUB_OUTPUT"):
            with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as out:
                out.write(f"build={str(decision).lower()}\n")
        return 0

    path = db_path(args.target)
    path.parent.mkdir(parents=True, exist_ok=True)
    if not args.stage_only:  # a full run starts from nothing: no state survives between runs
        for leftover in (path, path.with_name(path.name + ".wal")):
            leftover.unlink(missing_ok=True)
    yesterday = datetime.now(timezone.utc).date() - timedelta(days=1)
    hours = load_weather(path, START, yesterday, args.fixture)
    print(f"weather: {hours:,} hours")
    if args.stage_only:
        month = date.fromisoformat(f"{args.stage_only}-01")
        trips, strays = load_month(path, month, args.fixture)
        print(f"{month:%Y-%m}: {trips:,} trips staged ({strays:,} strays)")
        return 0
    if args.fixture:
        months = FIXTURE_MONTHS
    else:
        first = date.fromisoformat(f"{args.first}-01") if args.first else START
        last = date.fromisoformat(f"{args.last}-01") if args.last else latest_published()
        months = []
        while first <= last:
            months.append(first)
            first = add_months(first, 1)

    dbt(args.target, *DIMENSION_BUILD)
    for month in months:
        started = time.monotonic()
        trips, strays = load_month(path, month, args.fixture)
        loaded = time.monotonic()
        dbt_build(month, args.target)
        done = time.monotonic()
        print(f"{month:%Y-%m}: {trips:,} trips ({strays:,} strays excluded) in {done - started:.0f} s "
              f"(load {loaded - started:.0f} s, dbt {done - loaded:.0f} s)", flush=True)
    files = export_gold(path, EXPORT_DIR, months[-1])
    print(f"exported {len(files)} files to {EXPORT_DIR.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
