# REDCap to GIS: inspection data pipeline

## Problem

Inspection records collected in REDCap had coordinates but no map. I built a Python ETL in 2024 so the
program could see inspections by place.

- **My role:** [TODO]
- **Program:** [TODO]
- **Who used the web layer:** [TODO]

## What I built

A script that took a REDCap report to a point layer in seven steps:

1. Connect to the REDCap API.
2. Export the report to CSV.
3. Load the records into a pandas DataFrame.
4. Drop rows with empty coordinates.
5. Turn each coordinate pair into a Shapely point.
6. Build a GeoPandas GeoDataFrame.
7. Save it as a shapefile in EPSG:4326.

The shapefile was then loaded into **PostGIS**, where SQL cleaned it up: renaming shortened columns,
removing rows for certain user accounts, adding readable facility type, region and inspector names, and
setting the spatial reference.

Finally, the data was published as a **web layer from ArcGIS Pro**.

## Architecture

![Data processing workflow](docs/architecture-drawio.png)

## Original environment

Either of two conda environments:

- a clone of ArcGIS Pro's `arcgispro-py3` environment, or
- a standalone `pycap_env` with pandas, geopandas, shapely and PyCap, for machines without ArcGIS Pro.

## This rebuild

This repository is a small rebuild of the facility inspection pipeline, written to be shared. It contains
no original code, credentials or records: it runs on synthetic data, reads secrets and source field names
from untracked files, and replaces the web layer with a Streamlit and pydeck dashboard.

| Original | Rebuild |
|---|---|
| Credentials written into scripts | Read from `.env`, which git ignores |
| Source field names used throughout | Generic column names; the mapping lives in an untracked `config/field_map.yaml` |
| Shapefile as the intermediate file | GeoPackage, which keeps full column names |
| `shp2pgsql` piped into `psql` | `geopandas.to_postgis`, replacing the table on each run |
| Type names repeated in SQL | One file, `config/facility_types.yaml` |
| No offline mode | `--sample` runs on synthetic data |
| Web layer published from ArcGIS Pro | Streamlit and pydeck dashboard (`app.py`) |

## Run it with the sample data

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python src/pipeline.py --sample    # writes outputs/inspections.gpkg
streamlit run app.py
```

The sample has 300 rows. Ten have missing or bad coordinates on purpose, so 290 reach the map. The
dashboard runs the pipeline itself if the GeoPackage is missing. To regenerate the sample, run
`python scripts/make_fake_data.py`, then run the pipeline again.

To run against your own REDCap project, copy `.env.example` to `.env` and
`config/field_map.example.yaml` to `config/field_map.yaml`, fill both in, and run `python src/pipeline.py`.

## Limitations

- **All data is synthetic.** Facility names, inspectors, registry numbers, addresses, dates and
  coordinates are generated. Municipality names are real places, assigned to made-up points.
- **The live REDCap export is untested** in this rebuild.
- **The PostGIS load is untested** in this rebuild. It runs only when `DATABASE_URL` is set, needs the
  PostGIS extension, and **replaces** the `facility_inspections` table, including with `--sample`.
- **Nothing is published to ArcGIS Online.**
- Only the facility inspection pipeline is rebuilt. Region codes are not translated to names.
- Do not deploy the dashboard publicly with real records.
