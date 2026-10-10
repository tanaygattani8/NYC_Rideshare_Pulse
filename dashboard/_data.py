"""BigQuery access for dashboard pages: one client, one cost cap, gold as the default dataset.

Pages do `from _data import query` and write plain table names (`agg_take_rate_monthly`),
so every page reads gold and nothing else unless it deliberately spells out another dataset.
"""
import os

from google.cloud import bigquery  # auth = gcloud ADC locally, workload identity in Actions

PROJECT = os.environ.get("GCP_PROJECT", "nyc-rideshare-pulse")
_client = bigquery.Client(project=PROJECT)
_config = bigquery.QueryJobConfig(
    default_dataset=f"{PROJECT}.gold",
    maximum_bytes_billed=1_000_000_000,  # same 1 GB cap as ad-hoc bq; all of gold is far smaller
)


def query(sql: str):
    return _client.query(sql, job_config=_config).to_dataframe()
