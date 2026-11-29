"""Offline tests for pipeline/build.py (no network: they use the committed fixture).

Run from the repo root:  .venv/Scripts/python.exe pipeline/test_build.py
"""
import tempfile
from datetime import date
from pathlib import Path

import duckdb

from build import TRIP_SCHEMA, add_months, load_month, load_weather, month_source, published_latest, should_build


def test_add_months():
    assert add_months(date(2024, 12, 1), 1) == date(2025, 1, 1)
    assert add_months(date(2022, 1, 1), -1) == date(2021, 12, 1)


def test_month_source():
    assert month_source(date(2026, 8, 1), fixture=False).endswith("fhvhv_tripdata_2026-08.parquet")
    assert Path(month_source(date(2024, 12, 1), fixture=True)).exists()


def test_load_month_adds_missing_columns(db):
    assert load_month(db, date(2024, 12, 1), fixture=True) == (2000, 0)
    with duckdb.connect(str(db)) as con:   # 2024-12 predates the fee: column added, all NULL
        assert con.execute("select count(cbd_congestion_fee) from bronze.fhvhv_raw").fetchone()[0] == 0


def test_load_month_fixes_types(db):
    # TLC's zone IDs are 64-bit until 2023-01 and 32-bit after (the 2024-12 fixture mimics the
    # older files). Every month must load with the same declared types, or gold changes type mid-run.
    load_month(db, date(2024, 12, 1), fixture=True)
    with duckdb.connect(str(db)) as con:
        loaded = dict(con.execute("select column_name, data_type from information_schema.columns "
                                  "where table_name = 'fhvhv_raw'").fetchall())
    assert loaded == TRIP_SCHEMA, {c: (loaded.get(c), t) for c, t in TRIP_SCHEMA.items() if loaded.get(c) != t}


def test_load_month_counts_strays(db):
    assert load_month(db, date(2025, 1, 1), fixture=True) == (2000, 1)


def test_load_month_missing_raises(db):
    try:
        load_month(db, date(2021, 1, 1), fixture=True)
    except Exception:
        pass
    else:
        raise AssertionError("a month with no file must raise")
    with duckdb.connect(str(db)) as con:   # and nothing half-loaded is left behind
        assert con.execute("select count(*) from information_schema.tables "
                           "where table_name = 'fhvhv_raw'").fetchone()[0] == 0


def test_load_weather_fixture(db):
    assert load_weather(db, date(2024, 12, 1), date(2025, 1, 31), fixture=True) == 1488


def test_published_latest_unreachable_is_none():
    # First run / site not up yet: no answer is "nothing published", never a crash.
    assert published_latest("https://example.invalid/") is None


def test_should_build():
    assert should_build(None, date(2026, 9, 1))                  # nothing published yet
    assert not should_build(date(2026, 9, 1), date(2026, 9, 1))  # site already has TLC's newest
    assert should_build(date(2026, 8, 1), date(2026, 9, 1))      # TLC published a new month


if __name__ == "__main__":
    for name, test in list(globals().items()):
        if name.startswith("test_"):
            with tempfile.TemporaryDirectory() as tmp:
                db = Path(tmp) / "test.duckdb"
                test(db) if test.__code__.co_argcount else test()
            print("ok", name)
