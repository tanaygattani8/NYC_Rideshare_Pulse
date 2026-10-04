"""Load hourly NYC weather (Open-Meteo historical archive) into bronze.weather_hourly.

Always a full reload from 2022-01-01 to yesterday (UTC). The table is ~40k rows, so
replacing it each run is cheap, idempotent, and picks up Open-Meteo's revisions of
recent days automatically.

Usage (from repo root):  .venv/Scripts/python.exe pipeline/load_weather.py
Data: Open-Meteo.com, CC BY 4.0. Free for non-commercial use, no API key.
"""
import json
import os
import sys
import urllib.request
from datetime import datetime, timedelta, timezone

from google.cloud import bigquery  # installed with dbt-bigquery; auth = gcloud ADC

PROJECT = os.environ.get("GCP_PROJECT", "nyc-rideshare-pulse")
TABLE = f"{PROJECT}.bronze.weather_hourly"
START = "2022-01-01"  # backfill start; matches dim_date
LAT, LON = 40.7829, -73.9654  # Central Park, NYC's reference weather station
VARS = ["temperature_2m", "precipitation", "rain", "snowfall", "wind_speed_10m", "weather_code"]


def fetch(start: str, end: str) -> list[dict]:
    # timezone=GMT on purpose: with a named zone, Open-Meteo applies ONE fixed offset to the
    # whole response, mislabeling every hour on the other side of a DST change. We take UTC
    # and let dbt convert to NYC wall-clock with real DST rules.
    url = (
        "https://archive-api.open-meteo.com/v1/archive"
        f"?latitude={LAT}&longitude={LON}&start_date={start}&end_date={end}"
        f"&hourly={','.join(VARS)}&timezone=GMT"
    )
    with urllib.request.urlopen(url, timeout=120) as resp:
        hourly = json.load(resp)["hourly"]

    rows = []
    for i, t in enumerate(hourly["time"]):
        if hourly["temperature_2m"][i] is None:  # hour not observed yet
            continue
        rows.append({"hour_utc": t + ":00", **{v: hourly[v][i] for v in VARS}})
    return rows


def load(rows: list[dict]) -> int:
    client = bigquery.Client(project=PROJECT)
    schema = [bigquery.SchemaField("hour_utc", "TIMESTAMP", mode="REQUIRED")] + [
        bigquery.SchemaField(v, "INT64" if v == "weather_code" else "FLOAT64") for v in VARS
    ]
    config = bigquery.LoadJobConfig(schema=schema, write_disposition="WRITE_TRUNCATE")
    client.load_table_from_json(rows, TABLE, job_config=config).result()  # load jobs are free
    return client.get_table(TABLE).num_rows


if __name__ == "__main__":
    end = (datetime.now(timezone.utc).date() - timedelta(days=1)).isoformat()
    rows = fetch(START, end)
    loaded = load(rows)
    print(f"fetched {len(rows):,} hours ({START} .. {end}); {TABLE} has {loaded:,} rows")
    if loaded != len(rows):
        sys.exit("row count mismatch after load")  # same reconciliation rule as fct_trips
