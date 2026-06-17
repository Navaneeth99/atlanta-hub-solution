"""
Configuration for the Hub Placement Solution.

Paths point to value/ processed data so we reuse existing GTFS,
census, and GBFS outputs without re-fetching them.
"""

from __future__ import annotations
from pathlib import Path
import sys

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------
SOLUTION_DIR  = Path(__file__).resolve().parent.parent
SCRIPTS_DIR   = SOLUTION_DIR / "scripts"
OUTPUTS_DIR   = SOLUTION_DIR / "outputs"
MAPS_DIR      = OUTPUTS_DIR / "maps"
TABLES_DIR    = OUTPUTS_DIR / "tables"

# Re-use processed data from the value/ pipeline (one level up)
VALUE_DIR     = SOLUTION_DIR.parent / "value"
VALUE_PROC    = VALUE_DIR / "data" / "processed"
VALUE_SCRIPTS = VALUE_DIR / "scripts"

# Source data files
MARTA_STOPS_FILE    = VALUE_PROC / "marta_stops.geojson"
MARTA_ROUTES_BUS    = VALUE_PROC / "marta_routes_bus.geojson"
MARTA_ROUTES_RAIL   = VALUE_PROC / "marta_routes_rail.geojson"
ATLANTA_TRACTS_FILE = VALUE_PROC / "atlanta_tracts.geojson"
TRACT_GAPS_FILE     = VALUE_PROC / "tract_gap_metrics.geojson"
REACH_ZONES_FILE    = VALUE_PROC / "marta_reach_zones.geojson"
EQUITY_ZONES_FILE   = VALUE_PROC / "atldot_equity_zones.geojson"
SCOOTERS_FILE       = VALUE_PROC / "scooters_latest.geojson"

# Bike lanes — fetched by 01_place_hubs.py; may not exist yet
BIKE_LANES_FILE = VALUE_PROC / "bike_lanes.geojson"

# Solution outputs
HUB_SITES_FILE   = OUTPUTS_DIR / "hub_sites.geojson"
HUB_SUMMARY_FILE = TABLES_DIR  / "hub_summary.csv"
COVERAGE_FILE    = TABLES_DIR  / "coverage_comparison.csv"

# ---------------------------------------------------------------------------
# Geographic constants
# ---------------------------------------------------------------------------
WGS84      = "EPSG:4326"
METRIC_CRS = "EPSG:26916"          # UTM zone 16N — meters

# Atlanta bounding box (minlon, minlat, maxlon, maxlat)
ATLANTA_BBOX = (-84.55, 33.64, -84.28, 33.89)

# Atlanta centroid for map centering
ATLANTA_CENTER = (33.749, -84.388)

# ---------------------------------------------------------------------------
# Hub placement parameters
# ---------------------------------------------------------------------------
WALK_SPEED_M_PER_MIN = 40        # 4 km/h average walking pace
WALK_10MIN_M          = 400        # metres reachable in 10 min (800 = conservative)
WALK_5MIN_M           = 200
WALK_15MIN_M          = 600
WALK_20MIN_M          = 800

TARGET_COVERAGE       = 0.95       # 95% of Atlanta pop within 10-min walk of hub/stop
MAX_HUBS              = 400        # hard cap on hub count
MIN_SCOOTERS_PER_HUB  = 3         # design spec (annotation only)

# Candidate filtering thresholds
BIKE_PROXIMITY_M      = 100        # hub candidate must be within 300 m of a bike lane
STOP_PROXIMITY_M      = 500        # hub candidate must be within 300 m of a bus/rail stop

# Grid resolution for population sampling
GRID_SPACING_M        = 200        # metres between grid sample points

# ---------------------------------------------------------------------------
# Map styling
# ---------------------------------------------------------------------------
ISOCHRONE_COLORS = {
    "0-5min":   "#1a9850",   # deep green
    "5-10min":  "#91cf60",   # light green
    "10-15min": "#fee08b",   # yellow
    "15-20min": "#fc8d59",   # orange
    ">20min":   "#d73027",   # red
}

HUB_COLOR        = "#2c7bb6"   # blue hubs
RAIL_COLOR       = "#1d1d1d"
BUS_COLOR        = "#888888"
BIKE_EXIST_COLOR = "#0571b0"   # existing bike lanes
BIKE_PROP_COLOR  = "#f4a582"   # proposed/funded bike lanes

# Population density choropleth (matches value/scripts/07_make_maps.py YlOrRd)
POP_DENSITY_COLORS = [
    "#ffffcc", "#ffeda0", "#fed976", "#feb24c",
    "#fd8d3c", "#fc4e2a", "#e31a1c", "#bd0026", "#800026",
]

# Income quartile labels (from value/scripts/02_fetch_census_acs.py)
INCOME_QUARTILE_LABELS = {
    "Q1_low":   "Q1 — lowest income (<25th pct)",
    "Q2":       "Q2 — lower-middle income",
    "Q3":       "Q3 — upper-middle income",
    "Q4_high":  "Q4 — highest income (>75th pct)",
}
INCOME_QUARTILE_ORDER = ["Q1_low", "Q2", "Q3", "Q4_high"]

# ---------------------------------------------------------------------------
# ARC (Atlanta Regional Commission) bike/ped/trail endpoints — Oct 2025
# https://experience.arcgis.com/experience/730e25d780d346f0897b5a4316fbbbb8
# ---------------------------------------------------------------------------

# Existing dedicated bicycle & trail facilities
ARC_EXISTING_URL = (
    "https://services1.arcgis.com/Ug5xGQbHsD8zuZzM/arcgis/rest/services/"
    "Bike_Ped_Trails_Facilities_Oct_2025/FeatureServer/110/query"
)

# Funded/programmed facilities (will become existing in the coming years)
ARC_PROGRAMMED_URL = (
    "https://services1.arcgis.com/Ug5xGQbHsD8zuZzM/arcgis/rest/services/"
    "Programmed_Facilities_Oct_2025/FeatureServer/89/query"
)

# OSM Overpass fallback for bike paths
OVERPASS_URL = "https://overpass-api.de/api/interpreter"
OVERPASS_BIKE_QUERY = """
[out:json][timeout:90];
(
  way["highway"="cycleway"](33.64,-84.55,33.89,-84.28);
  way["highway"="path"]["bicycle"="designated"](33.64,-84.55,33.89,-84.28);
  way["highway"="path"]["bicycle"="yes"](33.64,-84.55,33.89,-84.28);
  way["highway"="footway"]["bicycle"="yes"](33.64,-84.55,33.89,-84.28);
  way["route"="bicycle"](33.64,-84.55,33.89,-84.28);
);
out body geom;
"""
OVERPASS_APP_NAME = "AtlantaFirstLastMileHubSolution/1.0"
OVERPASS_REFERER = "https://github.com/Navaneeth99"