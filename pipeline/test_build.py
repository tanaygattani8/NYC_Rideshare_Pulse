"""Offline tests for pipeline/build.py (no network: they use the committed fixture).

Run from the repo root:  .venv/Scripts/python.exe pipeline/test_build.py
"""
import http.server
import subprocess
import tempfile
import threading
import urllib.error
import urllib.request
from datetime import date
from pathlib import Path

import duckdb

import build
from build import (DBT, DIMENSION_BUILD, ROOT, TRIP_SCHEMA, add_months, latest_published, load_month,
                   load_weather, month_source, published_latest, should_build)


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


def test_load_month_downloads_the_whole_file_once(db):
    # TLC's server cuts off a GitHub runner after ~31 months of DuckDB's partial (Range) reads,
    # but serves every month as a plain whole-file download. So: no Range requests, a retry when
    # a connection drops or a download stops halfway, and no file left behind.
    data = (build.FIXTURE_DIR / "fhvhv_2025-01.parquet").read_bytes()
    requests = []

    class Flaky(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            requests.append((self.command, self.headers.get("Range")))
            self.close_connection = True
            if len(requests) == 1:
                return  # no answer at all, like a lost connection
            self.send_response(200)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data[:len(data) // 2] if len(requests) == 2 else data)

        do_HEAD = do_GET

        def log_message(self, *args):
            pass

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Flaky)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    real_url = build.URL
    try:
        build.URL = f"http://127.0.0.1:{server.server_port}/{{:%Y-%m}}.parquet"
        assert load_month(db, date(2025, 1, 1), fixture=False) == (2000, 1)
        assert requests == [("GET", None)] * 3, requests
        assert not list(db.parent.glob("*.parquet"))
    finally:
        build.URL = real_url
        server.shutdown()


def test_load_weather_fixture(db):
    assert load_weather(db, date(2024, 12, 1), date(2025, 1, 31), fixture=True) == 1488


def test_published_latest_unreachable_is_none():
    # First run / site not up yet: no answer is "nothing published", never a crash.
    assert published_latest("https://example.invalid/") is None


def test_latest_published_steps_back_only_on_not_published():
    # TLC answers 403 for unpublished months. Any other error (a 500, a timeout) must stop the
    # run, not quietly make it publish a month fewer; and an all-403 answer must not loop forever.
    newest = add_months(date.today().replace(day=1), -2)

    def tlc(code_for_other_months):
        def urlopen(req, timeout=None):
            if f"{newest:%Y-%m}" in req.full_url:
                return None
            raise urllib.error.HTTPError(req.full_url, code_for_other_months, "", {}, None)
        return urlopen

    real = urllib.request.urlopen
    try:
        urllib.request.urlopen = tlc(403)
        assert latest_published() == newest
        urllib.request.urlopen = tlc(500)
        try:
            latest_published()
            raise AssertionError("a 500 was read as 'not published'")
        except urllib.error.HTTPError as e:
            assert e.code == 500
        urllib.request.urlopen = lambda req, timeout=None: tlc(403)(
            urllib.request.Request("https://x/never"), timeout)
        try:
            latest_published()
            raise AssertionError("all-403 should stop")
        except RuntimeError:
            pass
    finally:
        urllib.request.urlopen = real


def test_dimension_build_runs_weather_gap_test():
    # The dimensions are built before any month is loaded: their own tests must run (the DST
    # weather-gap test included), the stg_trips tests must wait for a month.
    out = subprocess.run([str(DBT), "--no-use-colors", "ls", *DIMENSION_BUILD[1:], "--resource-type", "test",
                          "--target", "ci"], cwd=ROOT / "dbt", capture_output=True, text=True, encoding="utf-8")
    assert out.returncode == 0, out.stdout[-2000:]
    assert "assert_dim_weather_has_no_gaps" in out.stdout, out.stdout[-2000:]
    assert "stg_trips" not in out.stdout, out.stdout[-2000:]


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
