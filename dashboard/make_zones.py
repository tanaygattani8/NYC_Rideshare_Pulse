"""One-off: write dashboard/zones.geojson (TLC taxi-zone outlines) from BigQuery's public dataset.

Re-run from the repo root only if TLC redraws its zones (unchanged since 2017):
    .venv/Scripts/python.exe dashboard/make_zones.py
Shapes are simplified to ~20 m: invisible at city scale, and the file stays small.
The pipeline never runs this; zones.geojson is committed. Re-running needs a Google Cloud
project with BigQuery and `pip install google-cloud-bigquery` (not in requirements.txt).

TLC's shapefile (and so this table) labels every Corona shape 56 and every Governor's/Ellis/
Liberty Island shape 103, although the zone list also has 57, 104 and 105 with those names.
Which shape is 57 can't be recovered, so each name's shapes are merged into one outline and
the map counts 57's trips under 56, and 104's and 105's under 103 (MAP_ALIASES).
"""
import json
from pathlib import Path

from google.cloud import bigquery

client = bigquery.Client(project="nyc-rideshare-pulse")
rows = client.query(
    """
    with merged as (
        select cast(zone_id as int64) as zone_id, st_simplify(st_union_agg(zone_geom), 20) as geom
        from `bigquery-public-data.new_york_taxi_trips.taxi_zone_geom`
        group by 1
    )
    -- Simplifying collapses thin slivers into lines/points, giving GeometryCollections a
    -- choropleth can't draw. Keep only the 2-D (area) parts.
    select zone_id,
           st_asgeojson(st_union(array(select part from unnest(st_dump(geom)) as part
                                       where st_dimension(part) = 2))) as geometry
    from merged
    order by 1
    """,
    job_config=bigquery.QueryJobConfig(maximum_bytes_billed=1_000_000_000),
).result()

features = [{"type": "Feature", "properties": {"zone_id": r.zone_id}, "geometry": json.loads(r.geometry)}
            for r in rows]
MAP_ALIASES = {57: 56, 104: 103, 105: 103}  # zone without its own shape -> zone whose outline holds it
ids = [f["properties"]["zone_id"] for f in features]
assert ids == [i for i in range(1, 264) if i not in MAP_ALIASES], "zone ids changed: re-check MAP_ALIASES"
kinds = {f["geometry"]["type"] for f in features}
assert kinds <= {"Polygon", "MultiPolygon"}, f"undrawable geometry types: {kinds}"
out = Path(__file__).with_name("zones.geojson")
out.write_text(json.dumps({"type": "FeatureCollection", "features": features}, separators=(",", ":")))
print(f"{len(features)} zones, {out.stat().st_size / 1e6:.2f} MB -> {out}")
