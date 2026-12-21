"""Inspection map dashboard. Run with: streamlit run app.py"""
import json
import sys
from pathlib import Path

import altair as alt
import geopandas as gpd
import pydeck as pdk
import streamlit as st

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src"))
import pipeline  # noqa: E402

INSPECTIONS = ROOT / "data" / "inspections.geojson"
REGIONS = ROOT / "assets" / "regions.geojson"

TITLE = "Puerto Rico Environmental Health Department Equipment Inspections"
SUBTITLE = "Inspection locations by health region · REDCap → Python ETL → PostGIS"
REGION_COLORS = ["#7a1f2b", "#8a8f98", "#a0522d", "#2f5d8a", "#b59b7a", "#6b7a4b", "#6d4c6f", "#3d7a78"]
TYPE_COLORS = {
    "CDT / Clínica": "#00e5ff", "Centro de Radiología": "#ffd600", "Ciencias Forenses": "#ff1744",
    "Correccional": "#ff9100", "Dental": "#76ff03", "Educativa": "#d500f9", "Hospital": "#ff4081",
    "Industrial": "#eeeeee", "Oficina Privada": "#2979ff", "Puertos": "#1de9b6",
    "Radioterapia": "#ffab91", "Veterinaria": "#b388ff", "Unknown": "#9e9e9e",
}


def rgb(color, alpha=255):
    return [int(color[i:i + 2], 16) for i in (1, 3, 5)] + [alpha]


def sample_points():
    """Synthetic points, for deployments that do not have the private data file."""
    types = pipeline.read_yaml(pipeline.TYPES_YAML)
    sample = pipeline.transform(pipeline.extract(sample=True), types)
    sample["facility_type"] = sample["facility_type_name"].fillna("Unknown")
    sample["inspector"] = "Inspector #" + sample["inspector"].str.extract(r"(\d+)")[0].astype(int).astype(str)
    return sample[["address", "facility_type", "inspection_date", "inspector", "geometry"]].copy()


@st.cache_data
def load_data(use_sample):
    points = sample_points() if use_sample else gpd.read_file(INSPECTIONS, engine="pyogrio")
    towns = gpd.read_file(REGIONS, engine="pyogrio")
    # A point's region is that of the municipality it falls in, or the nearest one for shoreline points.
    joined = gpd.sjoin_nearest(
        points.to_crs("EPSG:32161"), towns[["RegionSalu", "geometry"]].to_crs("EPSG:32161"), how="left"
    )
    points["region"] = joined.loc[~joined.index.duplicated(), "RegionSalu"]
    points["lon"] = points.geometry.x
    points["lat"] = points.geometry.y
    points["date_label"] = points["inspection_date"].astype(str).str[:10]
    points["color"] = [rgb(TYPE_COLORS.get(t, TYPE_COLORS["Unknown"])) for t in points["facility_type"]]

    names = sorted(towns["RegionSalu"].unique())
    fills = {name: rgb(REGION_COLORS[i % len(REGION_COLORS)], 170) for i, name in enumerate(names)}
    shapes = json.loads(towns.to_json())
    for feature in shapes["features"]:
        feature["properties"]["fill"] = fills[feature["properties"]["RegionSalu"]]
    return points.drop(columns="geometry"), shapes


st.set_page_config(page_title=TITLE, page_icon=":material/map:", layout="wide")
use_sample = not INSPECTIONS.exists()
data, shapes = load_data(use_sample)

st.title(TITLE)
st.caption(SUBTITLE)
if use_sample:
    st.warning("Showing synthetic sample data. These are not real inspections.", icon=":material/science:")

shown = data
for column, label in {"region": "Region", "facility_type": "Facility type", "inspector": "Inspector"}.items():
    options = sorted(data[column].unique(), key=lambda v: (len(v), v) if column == "inspector" else (0, v))
    picked = st.sidebar.multiselect(label, options, placeholder="All")
    if picked:
        shown = shown[shown[column].isin(picked)]

inspectors = shown.loc[shown["inspector"] != "Not recorded", "inspector"]
cards = [
    (":material/fact_check: Inspections", len(shown)),
    (":material/category: Facility types", shown["facility_type"].nunique()),
    (":material/public: Regions", shown["region"].nunique()),
    (":material/badge: Inspectors", inspectors.nunique()),
]
for column, (label, value) in zip(st.columns(len(cards)), cards):
    column.metric(label, f"{value:,}", border=True)

if shown.empty:
    st.info("No inspections match these filters.")
    st.stop()

layers = [
    pdk.Layer(
        "GeoJsonLayer",
        data=shapes,
        get_fill_color="properties.fill",
        get_line_color=[255, 255, 255, 190],
        line_width_min_pixels=0.7,
        get_line_width=20,
        pickable=False,
    ),
    pdk.Layer(
        "ScatterplotLayer",
        data=shown[["lon", "lat", "color", "facility_type", "date_label", "address", "inspector"]],
        get_position=["lon", "lat"],
        get_fill_color="color",
        get_line_color=[255, 255, 255],
        stroked=True,
        line_width_min_pixels=1.2,
        get_radius=700,
        radius_min_pixels=4,
        radius_max_pixels=10,
        pickable=True,
    ),
]
st.pydeck_chart(
    pdk.Deck(
        layers=layers,
        initial_view_state=pdk.ViewState(latitude=18.22, longitude=-66.43, zoom=8.3),
        map_style=pdk.map_styles.CARTO_DARK,
        tooltip={"text": "{facility_type}\nInspected: {date_label}\n{address}\n{inspector}"},
    ),
    height=520,
)

types = shown["facility_type"].value_counts().rename_axis("type").reset_index(name="count")
regions = shown["region"].value_counts().rename_axis("region").reset_index(name="count")
left, right = st.columns(2)
with left:
    st.subheader("Facility types")
    st.altair_chart(
        alt.Chart(types).mark_arc(innerRadius=70, stroke="#0b0e14", strokeWidth=2).encode(
            theta="count:Q",
            color=alt.Color(
                "type:N", title=None,
                scale=alt.Scale(domain=list(TYPE_COLORS), range=list(TYPE_COLORS.values())),
                legend=alt.Legend(values=types["type"].tolist()),
            ),
            tooltip=[alt.Tooltip("type:N", title="Type"), alt.Tooltip("count:Q", title="Inspections")],
        ).properties(height=340)
    )
with right:
    st.subheader("Inspections by region")
    st.altair_chart(
        alt.Chart(regions).mark_bar(color="#00c2ff", cornerRadiusEnd=4).encode(
            x=alt.X("count:Q", title="Inspections"),
            y=alt.Y("region:N", sort="-x", title=None),
            tooltip=[alt.Tooltip("region:N", title="Region"), alt.Tooltip("count:Q", title="Inspections")],
        ).properties(height=340)
    )
