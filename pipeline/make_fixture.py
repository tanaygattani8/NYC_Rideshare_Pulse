"""One-off: build the small CI fixture in dbt/fixtures/ from real TLC and Open-Meteo data.

Two months, 2,000 sampled trips each, chosen to exercise the awkward cases offline:
  2024-12  file has no cbd_congestion_fee column (added by TLC in 2025-01), and 64-bit zone
           IDs like TLC's 2022-01..2023-01 files (the rest use 32-bit)
  2025-01  file has it, plus ONE planted stray trip dated 2024-12-31 (TLC files sometimes
           contain trips from another month; the pipeline must exclude and report them)
Weather: Open-Meteo hourly, UTC, 2024-12-01 .. 2025-01-31 (62 days x 24 h = 1,488 rows).

Re-run only to change the fixture (repo root):  .venv/Scripts/python.exe pipeline/make_fixture.py
"""
from datetime import date

import duckdb

from build import FIXTURE_DIR, TRIP_COLUMNS, fetch_weather, month_source

SAMPLE = 2000

con = duckdb.connect()
FIXTURE_DIR.mkdir(parents=True, exist_ok=True)
for month in (date(2024, 12, 1), date(2025, 1, 1)):
    url = month_source(month, fixture=False)
    present = {name for (name,) in con.execute(f"select name from parquet_schema('{url}')").fetchall()}
    cols = ", ".join(c for c in TRIP_COLUMNS if c in present)
    con.execute(f"create or replace table sample as select {cols} from read_parquet('{url}') "
                f"using sample {SAMPLE} rows (reservoir, 42)")
    if month == date(2024, 12, 1):  # mimic 2022-01..2023-01 files, whose zone IDs are 64-bit (32-bit after)
        con.execute("create or replace table sample as select * replace ("
                    "cast(PULocationID as bigint) as PULocationID, cast(DOLocationID as bigint) as DOLocationID) "
                    "from sample")
    if month == date(2025, 1, 1):  # the planted stray: a copy of one trip, moved to New Year's Eve
        con.execute("""insert into sample by name
            select * replace (timestamp '2024-12-31 23:45:00' as request_datetime,
                              timestamp '2024-12-31 23:50:00' as pickup_datetime,
                              timestamp '2025-01-01 00:10:00' as dropoff_datetime)
            from sample limit 1""")
    out = FIXTURE_DIR / f"fhvhv_{month:%Y-%m}.parquet"
    con.execute(f"copy sample to '{out.as_posix()}' (format parquet)")
    print(out.name, con.execute("select count(*) from sample").fetchone()[0], "rows")

weather = fetch_weather(date(2024, 12, 1), date(2025, 1, 31))
con.execute("create or replace table weather as select * from weather")
con.execute(f"copy weather to '{(FIXTURE_DIR / 'weather_hourly.parquet').as_posix()}' (format parquet)")
print("weather_hourly.parquet", len(weather), "rows")
