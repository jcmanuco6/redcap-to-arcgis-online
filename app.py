"""Inspection map dashboard. Run with: streamlit run app.py"""
import html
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
TYPE_PALETTE = ["#4FD1C5", "#63B3ED", "#F6AD55", "#FC8181", "#B794F4"]
OTHER, OTHER_COLOR = "Other", "#A0AEC0"
BACKGROUND = "#0b0e14"
STYLE = """
<style>
.block-container {padding-top: 3rem; padding-bottom: 2rem;}
h1.title {font-size: 1.5rem; font-weight: 600; padding: 0;}
h3 {font-size: 1.05rem; font-weight: 600;}
[data-testid="stMetricLabel"] * {white-space: normal; overflow: visible; text-overflow: clip;}
.legend {display: flex; flex-wrap: wrap; gap: .35rem 1rem; align-items: center; font-size: .8rem; opacity: .85;}
.legend b {font-weight: 600; min-width: 6.5rem;}
.legend i {display: inline-block; width: .65rem; height: .65rem; margin-right: .35rem;}
.legend i.dot {border-radius: 50%; border: 1px solid rgba(255,255,255,.8);}
</style>
"""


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
    # The five most common types keep their own color in every view; the rest are grouped.
    top = points["facility_type"].value_counts().index[: len(TYPE_PALETTE)]
    groups = dict(zip(top, TYPE_PALETTE))
    points["group"] = points["facility_type"].where(points["facility_type"].isin(top), OTHER)
    if (points["group"] == OTHER).any():
        groups[OTHER] = OTHER_COLOR
    points["color"] = [rgb(groups[g], 230) for g in points["group"]]

    names = sorted(towns["RegionSalu"].unique())
    region_colors = {name: REGION_COLORS[i % len(REGION_COLORS)] for i, name in enumerate(names)}
    shapes = json.loads(towns.to_json())
    for feature in shapes["features"]:
        feature["properties"]["fill"] = rgb(region_colors[feature["properties"]["RegionSalu"]], 89)  # 35%

    # Dissolve municipalities into region outlines; the small buffer closes slivers left by simplification.
    projected = towns[["RegionSalu", "geometry"]].to_crs("EPSG:32161")
    projected["geometry"] = projected.buffer(60)
    regions = projected.dissolve("RegionSalu")
    regions["geometry"] = regions.buffer(-60)
    outlines = json.loads(regions.to_crs("EPSG:4326").to_json())
    return points.drop(columns="geometry"), shapes, outlines, groups, region_colors


def legend(title, colors, dot=False):
    shape = ' class="dot"' if dot else ""
    items = "".join(
        f'<span><i{shape} style="background:{color}"></i>{html.escape(name)}</span>' for name, color in colors.items()
    )
    return f'<div class="legend"><b>{title}</b>{items}</div>'


st.set_page_config(page_title=TITLE, page_icon=":material/map:", layout="wide")
use_sample = not INSPECTIONS.exists()
data, shapes, outlines, groups, region_colors = load_data(use_sample)

st.html(STYLE)
st.html(f'<h1 class="title">{TITLE}</h1>')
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
        get_line_color=[255, 255, 255, 51],  # 20%
        line_width_units=pdk.types.String("pixels"),
        get_line_width=1,
        pickable=False,
    ),
    pdk.Layer(
        "GeoJsonLayer",
        data=outlines,
        filled=False,
        get_line_color=[255, 255, 255, 153],  # 60%
        line_width_units=pdk.types.String("pixels"),
        get_line_width=1.5,
        pickable=False,
    ),
    pdk.Layer(
        "ScatterplotLayer",
        data=shown[["lon", "lat", "color", "facility_type", "date_label", "address", "inspector"]],
        get_position=["lon", "lat"],
        get_fill_color="color",
        get_line_color=[255, 255, 255, 204],  # 80%
        stroked=True,
        line_width_units=pdk.types.String("pixels"),
        get_line_width=1,
        radius_units=pdk.types.String("pixels"),
        get_radius=4,
        pickable=True,
    ),
]
st.pydeck_chart(
    pdk.Deck(
        layers=layers,
        initial_view_state=pdk.ViewState(latitude=18.22, longitude=-66.43, zoom=8.1),
        map_style=pdk.map_styles.CARTO_DARK,
        tooltip={"text": "{facility_type}\nInspected: {date_label}\n{address}\n{inspector}"},
    ),
    height=520,
)

st.html(legend("Facility type", groups, dot=True) + legend("Health region", region_colors))

types = shown["group"].value_counts().reindex(list(groups), fill_value=0)
types = types.rename_axis("type").reset_index(name="count")
types["order"] = range(len(types))
regions = shown["region"].value_counts().rename_axis("region").reset_index(name="count")  # largest first

left, right = st.columns(2, gap="large")
with left:
    st.subheader("Facility types")
    ring = alt.Chart(types).mark_arc(innerRadius=108, outerRadius=124, stroke=BACKGROUND, strokeWidth=2).encode(
        theta=alt.Theta("count:Q", stack=True),
        order="order:Q",
        color=alt.Color(
            "type:N", legend=None, scale=alt.Scale(domain=list(groups), range=list(groups.values()))
        ),
        tooltip=[alt.Tooltip("type:N", title="Type"), alt.Tooltip("count:Q", title="Inspections")],
    )
    center = alt.Chart(alt.Data(values=[{"total": f"{len(shown):,}", "label": "inspections"}]))
    total = center.mark_text(fontSize=34, fontWeight=600, color="#f2f5f9", dy=-6).encode(text="total:N")
    caption = center.mark_text(fontSize=12, color="#a0aec0", dy=20).encode(text="label:N")
    st.altair_chart((ring + total + caption).properties(height=300))
with right:
    st.subheader("Inspections by region")
    base = alt.Chart(regions).encode(
        x=alt.X("count:Q", axis=None, scale=alt.Scale(domainMin=0, domainMax=int(regions["count"].max() * 1.12) + 1)),
        y=alt.Y("region:N", sort=regions["region"].tolist(), title=None, axis=alt.Axis(domain=False, ticks=False, grid=False)),
        tooltip=[alt.Tooltip("region:N", title="Region"), alt.Tooltip("count:Q", title="Inspections")],
    )
    bars = base.mark_bar(cornerRadiusEnd=3).encode(
        color=alt.Color(
            "region:N", legend=None,
            scale=alt.Scale(domain=list(region_colors), range=list(region_colors.values())),
        )
    )
    values = base.mark_text(align="left", dx=6, color="#f2f5f9").encode(text=alt.Text("count:Q", format=","))
    st.altair_chart((bars + values).properties(height=300).configure_view(stroke=None))
