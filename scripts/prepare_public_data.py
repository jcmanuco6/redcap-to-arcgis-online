"""Build the dashboard's GeoJSON files from shapefiles.

python scripts/prepare_public_data.py REPORT.shp [--inspectors OTHER.shp] [--regions MUNICIPIOS.shp]

Source field names are read from config/public_fields.yaml (not tracked by git).
"""
import argparse
import random
import re
from pathlib import Path

import geopandas as gpd
import pandas as pd
import yaml

ROOT = Path(__file__).resolve().parents[1]
FIELDS_YAML = ROOT / "config" / "public_fields.yaml"
TYPES_YAML = ROOT / "config" / "facility_types.yaml"
INSPECTIONS = ROOT / "data" / "inspections.geojson"
REGIONS = ROOT / "assets" / "regions.geojson"
NOT_RECORDED = "Not recorded"
LAT_RANGE = (17.8, 18.6)
LON_RANGE = (-68.0, -65.2)


def read_yaml(path):
    with path.open(encoding="utf-8") as f:
        return yaml.safe_load(f)


def text(series):
    return series.fillna("").astype(str).str.strip()


def date_text(series):
    return pd.to_datetime(series, errors="coerce").dt.strftime("%Y-%m-%d").fillna(NOT_RECORDED)


def inspector_labels(report, other_path, fields):
    """Match inspections to inspectors by registry number and return anonymous labels."""
    other = gpd.read_file(other_path)
    lookup = pd.DataFrame({
        "registry": text(other[fields["registry_number"]]),
        "date": date_text(other[fields["inspection_date"]]),
        "name": text(other[fields["inspector"]]),
    })
    excluded = set(fields.get("exclude_inspectors", []))
    lookup = lookup[(lookup.registry != "") & (lookup.name != "") & ~lookup.name.isin(excluded)]
    lookup = lookup.sort_values("date")
    # Prefer the same visit date, otherwise the latest visit for that registry number.
    by_visit = {(r.registry, r.date): r.name_ for r in lookup.rename(columns={"name": "name_"}).itertuples()}
    by_registry = dict(zip(lookup.registry, lookup.name))

    registries = text(report[fields["registry_number"]])
    dates = date_text(report[fields["inspection_date"]])
    names = [by_visit.get((r, d)) or by_registry.get(r) for r, d in zip(registries, dates)]

    # Numbers are assigned in random order so they reveal nothing about the names.
    unique = sorted({n for n in names if n})
    random.SystemRandom().shuffle(unique)
    labels = {name: f"Inspector #{i}" for i, name in enumerate(unique, 1)}
    return [labels.get(n, NOT_RECORDED) for n in names]


def clean_address(address, own_name, all_names):
    """Remove facility names that were typed into the address."""
    # Longer names first. Very short names of other facilities are skipped: they match ordinary words.
    names = sorted({n for n in all_names if len(n) > 10} | ({own_name} if len(own_name) > 4 else set()),
                   key=len, reverse=True)
    for name in names:
        address = re.sub(re.escape(name), "", address, flags=re.IGNORECASE)
    return re.sub(r"\s+", " ", address).strip(" ,;-") or NOT_RECORDED


def prepare_inspections(path, other_path):
    fields = read_yaml(FIELDS_YAML)
    types = {str(code): name for code, name in read_yaml(TYPES_YAML).items()}
    report = gpd.read_file(path)
    lat = pd.to_numeric(report[fields["latitude"]], errors="coerce")
    lon = pd.to_numeric(report[fields["longitude"]], errors="coerce")
    valid = lat.between(*LAT_RANGE) & lon.between(*LON_RANGE)

    facility_names = text(report[fields["facility_name"]])
    # Only these columns are ever written.
    out = pd.DataFrame({
        "lat": lat.round(5),
        "lon": lon.round(5),
        "address": [
            clean_address(a, n, facility_names)
            for a, n in zip(text(report[fields["address"]]), facility_names)
        ],
        "facility_type": text(report[fields["facility_type"]]).map(types).fillna("Unknown"),
        "inspection_date": date_text(report[fields["inspection_date"]]),
        "inspector": inspector_labels(report, other_path, fields) if other_path else NOT_RECORDED,
    })
    points = gpd.points_from_xy(lon[valid], lat[valid])
    gdf = gpd.GeoDataFrame(out[valid.values], geometry=points, crs="EPSG:4326")
    gdf.to_file(INSPECTIONS, driver="GeoJSON", COORDINATE_PRECISION=5)
    matched = (gdf.inspector != NOT_RECORDED).sum()
    print(f"{INSPECTIONS.name}: {len(gdf)} points, {(~valid).sum()} dropped for bad coordinates, "
          f"{matched} with an inspector")


def prepare_regions(path):
    towns = gpd.read_file(path).to_crs("EPSG:4326")[["municipio", "RegionSalu", "geometry"]]
    towns["geometry"] = towns.geometry.simplify(0.001, preserve_topology=True)
    towns.to_file(REGIONS, driver="GeoJSON", COORDINATE_PRECISION=5)
    print(f"{REGIONS.name}: {len(towns)} municipalities, {towns.RegionSalu.nunique()} regions")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("shapefile", type=Path, help="inspection report shapefile")
    parser.add_argument("--inspectors", type=Path, help="shapefile with an inspector per registry number")
    parser.add_argument("--regions", type=Path, help="municipality shapefile with a health region column")
    args = parser.parse_args()

    INSPECTIONS.parent.mkdir(exist_ok=True)
    REGIONS.parent.mkdir(exist_ok=True)
    prepare_inspections(args.shapefile, args.inspectors)
    if args.regions:
        prepare_regions(args.regions)


if __name__ == "__main__":
    main()
