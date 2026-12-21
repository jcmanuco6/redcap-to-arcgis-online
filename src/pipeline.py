"""Facility inspections: REDCap report (or sample CSV) -> GeoPackage and optional PostGIS."""
import argparse
import os
from pathlib import Path

import geopandas as gpd
import pandas as pd
import yaml
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
SAMPLE_CSV = ROOT / "sample" / "sample_inspections.csv"
TYPES_YAML = ROOT / "config" / "facility_types.yaml"
FIELD_MAP_YAML = ROOT / "config" / "field_map.yaml"
OUTPUT_GPKG = ROOT / "outputs" / "inspections.gpkg"
TABLE_NAME = "facility_inspections"

COLUMNS = [
    "inspector", "facility_type_code", "inspection_date", "registry_number",
    "facility_name", "address", "lat", "lon", "region", "municipality", "zip", "purpose",
]
# Puerto Rico, including Mona, Vieques and Culebra
LAT_RANGE = (17.8, 18.6)
LON_RANGE = (-68.0, -65.2)


def read_yaml(path):
    with path.open(encoding="utf-8") as f:
        return yaml.safe_load(f)


def rename_fields(records, field_map):
    """Rename source fields to the generic names and discard every unmapped field."""
    if sorted(field_map.values()) != sorted(COLUMNS):
        raise SystemExit(f"Field map must map exactly one field to each of: {', '.join(COLUMNS)}")
    df = pd.DataFrame(records)
    missing = [source for source in field_map if source not in df.columns]
    if missing:
        raise SystemExit(f"Fields in the field map but not in the report: {', '.join(missing)}")
    return df[list(field_map)].rename(columns=field_map)[COLUMNS]


def extract(sample):
    if sample:
        return pd.read_csv(SAMPLE_CSV, dtype=str, keep_default_na=False)

    if not FIELD_MAP_YAML.exists():
        raise SystemExit("config/field_map.yaml not found. Copy field_map.example.yaml and edit it.")
    names = ["REDCAP_URL", "REDCAP_TOKEN", "REDCAP_REPORT_ID"]
    missing = [name for name in names if not os.getenv(name)]
    if missing:
        raise SystemExit(f"Set these in .env: {', '.join(missing)}")

    from redcap import Project  # not needed for --sample

    project = Project(os.environ["REDCAP_URL"], os.environ["REDCAP_TOKEN"])
    records = project.export_report(os.environ["REDCAP_REPORT_ID"])
    if not records:
        raise SystemExit("The report returned no records; nothing was changed.")
    return rename_fields(records, read_yaml(FIELD_MAP_YAML))


def transform(df, facility_types):
    lat = pd.to_numeric(df["lat"], errors="coerce")
    lon = pd.to_numeric(df["lon"], errors="coerce")
    valid = lat.between(*LAT_RANGE) & lon.between(*LON_RANGE)
    print(f"Dropped {(~valid).sum()} rows without valid coordinates")

    out = df[valid].copy()
    out["lat"] = lat[valid]
    out["lon"] = lon[valid]

    codes = pd.to_numeric(out["facility_type_code"], errors="coerce")
    out["facility_type_code"] = codes.where(codes % 1 == 0).astype("Int64")
    out["facility_type_name"] = out["facility_type_code"].map(facility_types)
    unknown = out["facility_type_name"].isna().sum()
    if unknown:
        print(f"Warning: {unknown} rows have a missing or unknown facility type code")

    return gpd.GeoDataFrame(out, geometry=gpd.points_from_xy(out["lon"], out["lat"]), crs="EPSG:4326")


def load(gdf):
    OUTPUT_GPKG.parent.mkdir(exist_ok=True)
    gdf.to_file(OUTPUT_GPKG, layer="inspections", driver="GPKG")
    print(f"Wrote {len(gdf)} rows to {OUTPUT_GPKG.relative_to(ROOT)}")

    database_url = os.getenv("DATABASE_URL")
    if not database_url:
        print("DATABASE_URL not set; skipped PostGIS")
        return

    from sqlalchemy import create_engine

    gdf.to_postgis(TABLE_NAME, create_engine(database_url), if_exists="replace", index=False)
    print(f"Replaced PostGIS table {TABLE_NAME} with {len(gdf)} rows")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sample", action="store_true", help="read sample/sample_inspections.csv")
    args = parser.parse_args()

    load_dotenv(ROOT / ".env")
    df = extract(args.sample)
    print(f"Extracted {len(df)} rows")
    load(transform(df, read_yaml(TYPES_YAML)))


if __name__ == "__main__":
    main()
