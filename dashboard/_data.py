"""BigQuery access for dashboard pages: one client, one cost cap, gold as the default dataset.

Pages do `from _data import query` and write plain table names (`agg_take_rate_monthly`),
so every page reads gold and nothing else unless it deliberately spells out another dataset.
"""
import os

import pandas as pd
from google.cloud import bigquery  # auth = gcloud ADC locally, workload identity in Actions

PROJECT = os.environ.get("GCP_PROJECT", "nyc-rideshare-pulse")
_client = bigquery.Client(project=PROJECT)
_config = bigquery.QueryJobConfig(
    default_dataset=f"{PROJECT}.gold",
    maximum_bytes_billed=1_000_000_000,  # same 1 GB cap as ad-hoc bq; all of gold is far smaller
)


def query(sql: str) -> pd.DataFrame:
    df = _client.query(sql, job_config=_config).to_dataframe()
    # DATE columns arrive as db-dtypes' "dbdate"; plain timestamps index, compare and format
    # like every other date in pandas and plotly.
    for col in df.columns[df.dtypes.astype(str) == "dbdate"]:
        df[col] = pd.to_datetime(df[col])
    return df


def latest_month() -> pd.Timestamp:
    """Newest month in gold. Every 'latest' and 'last 12 months' on the site hangs off this."""
    return query("select max(month_start) as m from agg_take_rate_monthly").m.iloc[0]


def last_12_months(latest: pd.Timestamp, column: str = "month_start") -> str:
    """SQL predicate for the 12 months ending with `latest`: the 'typical pattern' window."""
    return f"date_trunc({column}, month) > date_sub(date '{latest:%Y-%m-%d}', interval 12 month)"
