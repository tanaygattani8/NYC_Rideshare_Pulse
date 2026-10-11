"""Process TLC HVFHV months into the warehouse, newest first, skipping months already in gold.

Per month:
  1. download the parquet file from TLC
  2. load it into bronze (replacing what was there); add columns older files lack
  3. check bronze's row count against the file's own footer
  4. dbt build for that month: stg_trips view -> gold tables (+ fct_trips if the month is
     one of the newest SILVER_MONTHS) -> their tests
  5. empty bronze, delete the local file
Then delete silver partitions older than the SILVER_MONTHS window.

Safe to stop and re-run at any point: "done" means present in all four incremental gold tables, and every
step overwrites instead of appending. Stops before the next month would exceed the daily
query budget. The Phase 3 monthly job is this same script finding one new month.

Usage (repo root):  .venv/Scripts/python.exe pipeline/backfill.py [--budget-gib 28] [--max-months N] [--month YYYY-MM]
"""
import argparse
import json
import os
import subprocess
import sys
import urllib.error
import urllib.request
from datetime import date
from pathlib import Path

import duckdb
from google.cloud import bigquery

PROJECT = os.environ.get("GCP_PROJECT", "nyc-rideshare-pulse")
BRONZE = f"{PROJECT}.bronze.fhvhv_raw"
START = date(2022, 1, 1)
SILVER_MONTHS = 6  # fct_trips keeps the newest 6 months (~4.4 GB physical)
URL = "https://d37ci6vzurychx.cloudfront.net/trip-data/fhvhv_tripdata_{:%Y-%m}.parquet"
ROOT = Path(__file__).resolve().parent.parent
# dbt is installed next to the Python running this script (venv Scripts/ on Windows, bin/ on Linux).
DBT = Path(sys.executable).with_name("dbt.exe" if os.name == "nt" else "dbt")
GIB = 2**30
# Columns some months lack (cbd_congestion_fee starts 2025-01). Added as NULL after loading;
# stg_trips turns that NULL into 0 because the fee did not exist yet.
LATE_COLUMNS = {"cbd_congestion_fee": "FLOAT64"}


def add_months(d: date, n: int) -> date:
    y, m = divmod(d.year * 12 + d.month - 1 + n, 12)
    return date(y, m + 1, 1)


def published(month: date) -> bool:
    try:
        urllib.request.urlopen(urllib.request.Request(URL.format(month), method="HEAD"), timeout=30)
        return True
    except urllib.error.HTTPError:  # TLC answers 403 for months not published yet
        return False


def query(client, sql: str) -> list:
    # Same 1 GB guard as ad-hoc queries; everything this script queries directly is tiny.
    return list(client.query(sql, job_config=bigquery.QueryJobConfig(maximum_bytes_billed=GIB)).result())


def bytes_billed_since(client, since) -> int:
    return sum(j.total_bytes_billed or 0 for j in client.list_jobs(min_creation_time=since) if j.job_type == "query")


def done_months(client) -> set[date]:
    # Done = present in EVERY incremental gold table. A run that died between models
    # leaves its month to be redone rather than half-present.
    rows = query(client, f"""
        select month_start as m from `{PROJECT}.gold.agg_hourly_demand` group by 1
        intersect distinct
        select date_trunc(pickup_date, month) from `{PROJECT}.gold.agg_zone_daily` group by 1
        intersect distinct
        select month_start from `{PROJECT}.gold.agg_trip_distributions` group by 1
        intersect distinct
        select month_start from `{PROJECT}.gold.agg_borough_flows` group by 1""")
    return {r.m for r in rows}


def load_bronze(client, month: date) -> int:
    path = ROOT / "data" / "raw" / f"fhvhv_{month:%Y-%m}.parquet"
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)  # data/ is gitignored, so absent on a fresh clone
        part = path.with_suffix(".part")  # a crash mid-download never leaves a "complete" file
        urllib.request.urlretrieve(URL.format(month), part)
        part.rename(path)

    con = duckdb.connect()
    expected = con.execute(f"select num_rows from parquet_file_metadata('{path.as_posix()}')").fetchone()[0]
    strays = con.execute(f"""select count(*) from '{path.as_posix()}'
        where pickup_datetime < timestamp '{month}' or pickup_datetime >= timestamp '{add_months(month, 1)}'""").fetchone()[0]
    if strays:
        print(f"  warning: {strays:,} trips dated outside {month:%Y-%m}; gold's reconciliation test will flag them")

    config = bigquery.LoadJobConfig(
        source_format=bigquery.SourceFormat.PARQUET,
        write_disposition="WRITE_TRUNCATE",  # bronze only ever holds the month being processed
        time_partitioning=bigquery.TimePartitioning(field="pickup_datetime"),  # never set expiration
        clustering_fields=["PULocationID", "hvfhs_license_num"],
    )
    with open(path, "rb") as f:
        client.load_table_from_file(f, BRONZE, job_config=config).result()  # load jobs are free

    present = {field.name for field in client.get_table(BRONZE).schema}
    for column, type_ in LATE_COLUMNS.items():
        if column not in present:
            query(client, f"alter table `{BRONZE}` add column {column} {type_}")

    loaded = client.get_table(BRONZE).num_rows
    if loaded != expected:
        sys.exit(f"{month:%Y-%m}: bronze has {loaded:,} rows but the file says {expected:,}")
    return expected


def dbt_build(month: date, recent: bool) -> None:
    select = ["--select", "stg_trips+"] + ([] if recent else ["--exclude", "fct_trips"])
    cmd = [str(DBT), "--no-use-colors", "build", *select, "--vars", json.dumps({"month": f"{month}"})]
    result = subprocess.run(cmd, cwd=ROOT / "dbt", capture_output=True, text=True, encoding="utf-8",
                            env={**os.environ, "PYTHONIOENCODING": "utf-8"})
    if result.returncode != 0:
        print(result.stdout[-4000:])
        if "quota" in result.stdout.lower():
            sys.exit("Daily query quota reached. Re-run after midnight Pacific; this month will simply be redone.")
        sys.exit(f"dbt build failed for {month:%Y-%m}; bronze still holds it for inspection")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--budget-gib", type=float, default=28, help="stay under this much billed per day (quota is 30)")
    parser.add_argument("--max-months", type=int, default=None)
    parser.add_argument("--month", help="YYYY-MM: (re)process just this month, even if already done "
                                        "(e.g. after TLC republishes it)")
    args = parser.parse_args()

    client = bigquery.Client(project=PROJECT)
    pacific_midnight = query(client, "select timestamp(current_date('America/Los_Angeles'), 'America/Los_Angeles') as t")[0].t
    used = bytes_billed_since(client, pacific_midnight)

    latest = date.today().replace(day=1)
    while not published(latest):
        latest = add_months(latest, -1)
    silver_start = add_months(latest, -(SILVER_MONTHS - 1))
    done = done_months(client)
    todo, m = [], latest
    while m >= START:
        if m not in done:
            todo.append(m)
        m = add_months(m, -1)
    todo = [date.fromisoformat(f"{args.month}-01")] if args.month else todo[: args.max_months]
    print(f"latest TLC month {latest:%Y-%m} | done {len(done)} | to do {len(todo)} | "
          f"used today {used / GIB:.1f} of {args.budget_gib:g} GiB budget")

    if todo:  # gold joins hourly weather, so make sure it covers the new months first
        subprocess.run([sys.executable, str(ROOT / "pipeline" / "load_weather.py")], check=True)
        subprocess.run([str(DBT), "--no-use-colors", "-q", "build", "--select", "dim_weather"],
                       cwd=ROOT / "dbt", check=True, env={**os.environ, "PYTHONIOENCODING": "utf-8"})

    estimate = {True: 8 * GIB, False: 4 * GIB}  # replaced by measured cost after each month
    for month in todo:
        recent = month >= silver_start
        if used + estimate[recent] > args.budget_gib * GIB:
            print(f"Stopping: {month:%Y-%m} would exceed today's budget. Re-run tomorrow to continue.")
            break
        before = query(client, "select current_timestamp() as t")[0].t
        rows = load_bronze(client, month)
        dbt_build(month, recent)
        query(client, f"truncate table `{BRONZE}`")
        (ROOT / "data" / "raw" / f"fhvhv_{month:%Y-%m}.parquet").unlink()
        cost = bytes_billed_since(client, before)
        used += cost
        estimate[recent] = cost
        print(f"{month:%Y-%m} done: {rows:,} trips | {'gold + silver' if recent else 'gold only'} | "
              f"{cost / GIB:.2f} GiB | today {used / GIB:.1f} GiB")

    # Whole-partition deletes on the partition column bill 0 bytes.
    query(client, f"delete from `{PROJECT}.silver.fct_trips` where pickup_date < '{silver_start}'")


if __name__ == "__main__":
    main()
