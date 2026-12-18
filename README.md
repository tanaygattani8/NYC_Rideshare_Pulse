# NYC Rideshare Pulse

[![ci](https://github.com/tanaygattani8/NYC_Rideshare_Pulse/actions/workflows/ci.yml/badge.svg)](https://github.com/tanaygattani8/NYC_Rideshare_Pulse/actions/workflows/ci.yml)
[![pipeline](https://github.com/tanaygattani8/NYC_Rideshare_Pulse/actions/workflows/pipeline.yml/badge.svg)](https://github.com/tanaygattani8/NYC_Rideshare_Pulse/actions/workflows/pipeline.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

Every Uber and Lyft trip in New York City since January 2022 (over a billion of them), modeled
with DuckDB and dbt and published as a live dashboard that rebuilds itself whenever the city
releases a new month.

**Live dashboard: https://tanaygattani8.github.io/NYC_Rideshare_Pulse/**

The data is NYC Taxi & Limousine Commission's real High-Volume For-Hire Vehicle trip records,
not a sample and not a synthetic dataset. It runs on free tools only: no servers, no cloud
account, no secrets, nothing that can bill or expire.

## What the data shows

Through October 2026: 58 months, 1.14 billion trips, $29.5 billion in base fares.
Comparisons are 2022 against the 12 months to October 2026, in nominal dollars.

- **The platforms keep a bigger cut.** The take rate (the share of the base fare that doesn't
  reach the driver) rose from 21.3% to 23.0%. Uber's moved most, from 20.7% to 23.0%; Lyft's
  barely changed (22.9% to 23.2%).
- **More rides, pricier rides.** Trips grew from 17.7M to 21.2M a month (+20%) and the average
  base fare from $23.71 to $27.64 (+17%). Uber's share of trips held steady at 72%.
- **Airports top the map.** LaGuardia (2.0% of all pickups) and JFK (1.6%) are the two busiest
  pickup zones of the 263 in the city.
- **Saturday night is ~9× the quiet hours.** About 48,500 trips an hour at 7 pm on Saturdays
  against about 5,200 at 3 am on Tuesdays.
- **Congestion pricing shows up in fares.** Since Manhattan's congestion relief zone opened in
  January 2025, riders have paid $227M in the per-trip fee: $124.2M in 2025 and $102.8M in 2026
  through October.

The dashboard has the detail: demand by hour and weather, a zone map, fare and wait
distributions, airport and borough flows, and the take rate month by month.

## How it works

```
 NYC TLC monthly files ──┐
 Open-Meteo hourly ──────┤
                         ▼
 ┌─ DuckDB + dbt, rebuilt from scratch on every run ──────────────────────┐
 │  bronze        one month of raw trips, fixed column types              │
 │    ▼                                                                   │
 │  silver        cleaned trips view + date, zone, weather dimensions     │
 │    ▼                                                                   │
 │  gold          7 marts, history since 2022 (tested every month)        │
 └────────────────────────────────────────────────────────────────────────┘
                         ▼
          parquet files ──► Quarto dashboard on GitHub Pages
```

- **One month at a time.** [`pipeline/build.py`](pipeline/build.py) downloads a month's file
  (~500 MB, ~20M trips), loads it into bronze with fixed column types, checks the row count
  against the file's own footer, then runs `dbt build` for that month. Every dbt test has to pass
  before the next month starts, and a failure stops the run before anything is published.
- **Stateless.** Each run starts from an empty database and rebuilds all of history from TLC's
  files, so corrections TLC makes to old months are picked up on the next rebuild and nothing
  has to be stored between runs.
- **Medallion models in dbt.** Silver is a star schema: a cleaned trips view plus date, zone
  and weather dimensions. Gold is seven wide marts the dashboard reads directly. Trips dated
  outside their file's month are excluded and reported.
- **Automated with GitHub Actions.** [`ci.yml`](.github/workflows/ci.yml) runs on every push: unit
  tests, the full pipeline over a small committed sample (offline), and a dashboard render.
  [`pipeline.yml`](.github/workflows/pipeline.yml) checks TLC daily and, when a new month is out,
  rebuilds everything (about 30 minutes) and redeploys the site.

| Layer | Tool |
|---|---|
| Storage and compute | [DuckDB](https://duckdb.org) |
| Transformation and tests | [dbt](https://www.getdbt.com) (dbt-duckdb) |
| Dashboard | [Quarto](https://quarto.org) + Plotly |
| Orchestration and hosting | GitHub Actions + GitHub Pages |

## Run it yourself

You need Python 3.12, `curl` (built into Windows 10+, macOS and Linux) and, for the dashboard,
[Quarto 1.10](https://quarto.org/docs/download/).

```bash
git clone https://github.com/tanaygattani8/NYC_Rideshare_Pulse.git
cd NYC_Rideshare_Pulse
python -m venv .venv
.venv/bin/pip install -r requirements.txt          # Windows: .venv\Scripts\pip

# Quick check, offline (about 30 s): two sample months through every model and test
.venv/bin/python pipeline/build.py --fixture --target ci

# The real thing: every month from TLC (about 30 min on a fast connection, ~2 GB of disk)
.venv/bin/python pipeline/build.py
.venv/bin/python pipeline/build.py --from 2026-08 --to 2026-10   # or just a few months

# The dashboard, from whatever the last build exported
QUARTO_PYTHON="$PWD/.venv/bin/python" quarto render dashboard   # site lands in dashboard/_site/
```

Unit tests: `.venv/bin/python pipeline/test_build.py`. The gold tables are also published as
parquet files you can query without running anything, linked from the dashboard's home page.

## Repository layout

```
pipeline/    build.py (the whole run), its tests, and the script that made the CI sample
dbt/         models (silver, gold), tests, macros, the taxi-zone seed, the CI sample
dashboard/   Quarto pages, data access (_data.py), theme
.github/     ci.yml and pipeline.yml
```

## What's next

A fare-prediction model is in progress: predicting the base fare from what's known when a ride
is requested, trained on earlier months and tested on later ones, from a linear baseline up to
gradient-boosted trees. It will get its own dashboard page.
[PROJECT_SUMMARY.md](PROJECT_SUMMARY.md) covers the design choices and the options that were
considered and rejected.

## Data and credits

- Trips: [NYC Taxi & Limousine Commission trip record data](https://www.nyc.gov/site/tlc/about/tlc-trip-record-data.page)
  (High-Volume For-Hire Vehicle records), published by the City of New York.
- Weather: [Open-Meteo](https://open-meteo.com) historical archive, CC BY 4.0.
- Taxi zones: NYC TLC taxi zone lookup and boundaries.

Code is under the [MIT License](LICENSE). The data belongs to its publishers and keeps their terms.
