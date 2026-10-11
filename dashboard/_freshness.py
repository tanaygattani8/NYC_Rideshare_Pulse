"""Quarto pre-render step: writes _variables.yml so every page footer says how fresh the data is."""
from datetime import datetime, timezone

from _data import latest_month

with open("_variables.yml", "w", encoding="utf-8") as f:
    f.write(f'data_through: "{latest_month():%b %Y}"\n'
            f'built: "{datetime.now(timezone.utc):%d %b %Y}"\n')
