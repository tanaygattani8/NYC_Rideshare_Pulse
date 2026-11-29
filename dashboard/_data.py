"""Data access for dashboard pages: DuckDB in-process over the gold parquet files that
pipeline/build.py exports to dashboard/data/.

Each file becomes a view named after it, so pages write plain table names
(`agg_take_rate_monthly`). No server, no account, nothing to bill: the site is built from files.
"""
from pathlib import Path

import duckdb
import pandas as pd

DATA = Path(__file__).with_name("data")
_con = duckdb.connect()
for _file in sorted(DATA.glob("*.parquet")):
    _con.execute(f"create view {_file.stem} as select * from read_parquet('{_file.as_posix()}')")


def query(sql: str) -> pd.DataFrame:
    return _con.execute(sql).df()


def latest_month() -> pd.Timestamp:
    """Newest month in gold. Every 'latest' and 'last 12 months' on the site hangs off this."""
    return pd.Timestamp(query("select max(month_start) as m from agg_take_rate_monthly").m.iloc[0])


def last_12_months(latest: pd.Timestamp, column: str = "month_start") -> str:
    """SQL predicate for the 12 months ending with `latest`: the 'typical pattern' window."""
    return f"date_trunc('month', {column}) > date '{latest:%Y-%m-%d}' - interval 12 month"
