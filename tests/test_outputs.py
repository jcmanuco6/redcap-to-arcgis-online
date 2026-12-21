"""Checks on the dashboard data, the region polygons and the sample pipeline."""
import json
import sys
from datetime import date
from pathlib import Path

import geopandas as gpd
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import pipeline  # noqa: E402

INSPECTIONS = ROOT / "data" / "inspections.geojson"
REGIONS = ROOT / "assets" / "regions.geojson"
COLUMNS = {"lat", "lon", "address", "facility_type", "inspection_date", "inspector"}
# Metres. The polygons are simplified by about 100 m, so a shoreline point can fall just outside.
SHORE_TOLERANCE = 100
real_data = pytest.mark.skipif(not INSPECTIONS.exists(), reason="data/inspections.geojson is not present")


@pytest.fixture(scope="module")
def points():
    return gpd.read_file(INSPECTIONS)


@pytest.fixture(scope="module")
def properties():
    """Properties exactly as written in the file, before any type conversion."""
    features = json.loads(INSPECTIONS.read_text(encoding="utf-8"))["features"]
    return [feature["properties"] for feature in features]


@pytest.fixture(scope="module")
def towns():
    return gpd.read_file(REGIONS)


@real_data
def test_row_count(properties):
    assert len(properties) == 520


@real_data
def test_crs(points):
    assert points.crs.to_epsg() == 4326


@real_data
def test_only_expected_columns(properties):
    for row in properties:
        assert set(row) == COLUMNS


@real_data
def test_no_identifying_columns(properties):
    names = {key.lower() for row in properties for key in row}
    assert not [n for n in names for banned in ("name", "phone", "user") if banned in n]


@real_data
def test_points_inside_puerto_rico(points):
    assert points.geometry.y.between(*pipeline.LAT_RANGE).all()
    assert points.geometry.x.between(*pipeline.LON_RANGE).all()


@real_data
def test_coordinate_columns_match_geometry(points):
    assert (points["lat"] - points.geometry.y).abs().max() < 1e-4
    assert (points["lon"] - points.geometry.x).abs().max() < 1e-4


@real_data
def test_points_inside_a_municipality(points, towns):
    land = towns.to_crs("EPSG:32161").geometry.union_all()
    assert points.to_crs("EPSG:32161").geometry.distance(land).max() <= SHORE_TOLERANCE


@real_data
def test_inspector_labels(properties):
    import re

    for row in properties:
        assert re.fullmatch(r"Inspector #\d+|Not recorded", row["inspector"]), row["inspector"]


@real_data
def test_facility_type_never_empty(properties):
    assert all(str(row["facility_type"] or "").strip() for row in properties)


@real_data
def test_dates_parse(properties):
    for row in properties:
        date.fromisoformat(row["inspection_date"][:10])


def test_regions(towns):
    assert towns.crs.to_epsg() == 4326
    assert len(towns) == 78
    assert towns["municipio"].nunique() == 78
    assert towns["RegionSalu"].nunique() == 7


def test_sample_pipeline():
    extracted = pipeline.extract(sample=True)
    result = pipeline.transform(extracted, pipeline.read_yaml(pipeline.TYPES_YAML))
    assert len(extracted) == 300
    assert len(result) == 290
