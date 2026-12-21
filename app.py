"""Dashboard for the inspections GeoPackage. Run with: streamlit run app.py"""
import os
import subprocess
import sys
from pathlib import Path

import geopandas as gpd
import pydeck as pdk
import streamlit as st

ROOT = Path(__file__).resolve().parent
GPKG = ROOT / "outputs" / "inspections.gpkg"
FILTERS = {"region": "Region", "facility_type_name": "Facility type", "inspector": "Inspector"}


@st.cache_resource
def ensure_data():
    """Build the GeoPackage from the sample data if it is missing."""
    if GPKG.exists():
        return
    # An empty DATABASE_URL keeps the dashboard from writing fake data to PostGIS.
    subprocess.run(
        [sys.executable, str(ROOT / "src" / "pipeline.py"), "--sample"],
        check=True,
        env={**os.environ, "DATABASE_URL": ""},
    )


st.set_page_config(page_title="Facility inspections", layout="wide")
ensure_data()

data = gpd.read_file(GPKG).drop(columns="geometry")
data["facility_type_name"] = data["facility_type_name"].fillna("Unknown")

st.title("Facility inspections")
st.caption("The bundled sample data is synthetic: facilities, inspectors, addresses and locations are made up.")

shown = data
for column, label in FILTERS.items():
    picked = st.sidebar.multiselect(label, sorted(data[column].dropna().unique()), placeholder="All")
    if picked:
        shown = shown[shown[column].isin(picked)]

first, second, third = st.columns(3)
first.metric("Inspections", len(shown))
second.metric("Facility types", shown["facility_type_name"].nunique())
third.metric("Inspectors", shown["inspector"].nunique())

if shown.empty:
    st.info("No inspections match these filters.")
    st.stop()

points = pdk.Layer(
    "ScatterplotLayer",
    data=shown[["lon", "lat", "facility_name", "facility_type_name", "municipality"]],
    get_position=["lon", "lat"],
    get_fill_color=[200, 60, 40, 180],
    get_radius=900,
    radius_min_pixels=3,
    radius_max_pixels=9,
    pickable=True,
)
st.pydeck_chart(
    pdk.Deck(
        layers=[points],
        initial_view_state=pdk.ViewState(latitude=18.22, longitude=-66.45, zoom=7.8),
        map_style=None,  # follow the Streamlit theme; needs no map token
        tooltip={"text": "{facility_name}\n{facility_type_name}\n{municipality}"},
    )
)

st.subheader("Inspections by facility type")
counts = shown["facility_type_name"].value_counts().rename_axis("Facility type").reset_index(name="Inspections")
st.bar_chart(counts, x="Facility type", y="Inspections", horizontal=True)
