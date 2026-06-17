"""Shared configuration for the MARTA first/last-mile data pipeline.

Every fetch/analysis script imports paths and constants from here so the
pipeline stays consistent. Scope is the City of Atlanta (see ATLANTA_PLACE_FIPS
and the bounding box used to clip regional datasets).
"""

from __future__ import annotations

import os
from pathlib import Path

import requests
from dotenv import load_dotenv
from requests.adapters import HTTPAdapter

try:  # urllib3 ships with requests; Retry import path is stable
    from urllib3.util.retry import Retry
except Exception:  # pragma: no cover
    Retry = None

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------
SCRIPTS_DIR = Path(__file__).resolve().parent
VALUE_DIR = SCRIPTS_DIR.parent
DATA_DIR = VALUE_DIR / "data"
RAW_DIR = DATA_DIR / "raw"
PROCESSED_DIR = DATA_DIR / "processed"
OUTPUTS_DIR = VALUE_DIR / "outputs"
MAPS_DIR = OUTPUTS_DIR / "maps"
TABLES_DIR = OUTPUTS_DIR / "tables"

for _d in (RAW_DIR, PROCESSED_DIR, MAPS_DIR, TABLES_DIR):
    _d.mkdir(parents=True, exist_ok=True)

# ---------------------------------------------------------------------------
# Environment / API keys
# ---------------------------------------------------------------------------
load_dotenv(VALUE_DIR / ".env")
CENSUS_API_KEY = os.getenv("CENSUS_API_KEY", "")

# ---------------------------------------------------------------------------
# Geographic scope: City of Atlanta
# ---------------------------------------------------------------------------
STATE_FIPS_GA = "13"
# Counties that overlap the City of Atlanta (Fulton is dominant, DeKalb partial).
ATLANTA_COUNTY_FIPS = ["121", "089"]  # 121 = Fulton, 089 = DeKalb
ATLANTA_PLACE_FIPS = "04000"          # Census "place" code for Atlanta city

# Rough bounding box for the City of Atlanta (lon/lat, WGS84) used to clip
# large regional feeds (LODES, GBFS) before precise spatial joins.
# minx, miny, maxx, maxy
ATLANTA_BBOX = (-84.55, 33.64, -84.28, 33.89)

# Projected CRS for distance math in meters (UTM zone 16N / NAD83).
METRIC_CRS = "EPSG:26916"
WGS84 = "EPSG:4326"

# ---------------------------------------------------------------------------
# HTTP
# ---------------------------------------------------------------------------
# MARTA (and some other transit hosts) block the default python-requests UA.
HTTP_HEADERS = {
    "User-Agent": "MARTA-first-last-mile-diagnostic/1.0",
    "Accept": "*/*",
}

# ---------------------------------------------------------------------------
# Data source URLs
# ---------------------------------------------------------------------------
MARTA_GTFS_URL = "https://itsmarta.com/google_transit_feed/google_transit.zip"

GBFS_FEEDS = {
    "bird": "https://mds.bird.co/gbfs/v2/public/atlanta/gbfs.json",
    "lime": "https://data.lime.bike/api/partners/v2/gbfs/atlanta/gbfs.json",
}

# ATLDOT bicycle infrastructure (ArcGIS REST feature layer).
ATLDOT_BIKE_ROUTES_URL = (
    "https://gis.atlantaga.gov/dpcd/rest/services/OpenDataService1/"
    "MapServer/30/query"
)

# Census TIGERweb tract geometry (ArcGIS REST), current vintage.
TIGER_TRACTS_URL = (
    "https://tigerweb.geo.census.gov/arcgis/rest/services/TIGERweb/"
    "Tracts_Blocks/MapServer/0/query"
)

# LEHD LODES Workplace Area Characteristics (jobs by work block), Georgia.
# JT00 = all jobs, S000 = total. Year set to latest available; adjust if 404.
LODES_YEAR = "2021"
LODES_WAC_URL = (
    f"https://lehd.ces.census.gov/data/lodes/LODES8/ga/wac/"
    f"ga_wac_S000_JT00_{LODES_YEAR}.csv.gz"
)
# Crosswalk maps block GEOIDs to tracts/counties.
LODES_XWALK_URL = "https://lehd.ces.census.gov/data/lodes/LODES8/ga/ga_xwalk.csv.gz"

# ---------------------------------------------------------------------------
# Analysis parameters
# ---------------------------------------------------------------------------
# Distance thresholds in meters.
WALK_TO_STOP_M = 805        # ~0.5 mile, standard transit walkshed
SCOOTER_NEARBY_M = 400      # ~0.25 mile, "is a scooter findable from my door"
JOBS_BUFFER_M = 805         # jobs considered "near transit" within 0.5 mile

# ACS variables (2022 5-year): median household income, vehicle availability.
ACS_YEAR = 2022
ACS_VARIABLES = {
    "B19013_001E": "median_hh_income",
    "B08201_001E": "households_total",
    "B08201_002E": "households_no_vehicle",
    "B17001_001E": "poverty_universe",
    "B17001_002E": "poverty_below",
    "B01003_001E": "population_total",
}

# GBFS sampling windows (informational; used to label snapshot files).
GBFS_SAMPLE_WINDOWS = ("weekday_am", "weekday_pm", "weekend_midday")

# ---------------------------------------------------------------------------
# Improper-parking impact module (scripts 08-11)
# ---------------------------------------------------------------------------
# ATLDOT OpenDataService1 layers used to flag proxy parking violations.
OPENDATA_BASE = (
    "https://gis.atlantaga.gov/dpcd/rest/services/OpenDataService1/MapServer"
)
OPENDATA_LAYERS = {
    "parks": 26,           # parking inside a park is a clear violation
    "buildings": 10,       # on a building footprint -> entrance/sidewalk obstruction proxy
    "trails": 32,          # MultiuseTrails incl. BeltLine no-parking corridor
    "transit_stops": 29,   # blocking a bus stop -> transit-access obstruction
    "rail": 28,            # MARTA rail station entrances
}

# SeeClickFix is a public ATL311 intake channel with an open API.
SEECLICKFIX_URL = "https://seeclickfix.com/api/v2/issues"
SEECLICKFIX_PLACE = "atlanta"
# Keywords used to filter issues down to dockless-device parking complaints.
SCOOTER_COMPLAINT_TERMS = (
    "scooter", "e-scooter", "escooter", "bird", "lime", "dockless",
    "bike share", "bikeshare", "spin",
)

# Proxy-violation distance thresholds (meters).
PARK_BUFFER_M = 0          # inside park polygon (0 = strict containment)
BUILDING_BUFFER_M = 0      # on building footprint
BELTLINE_BUFFER_M = 15     # within 15 m of a multiuse trail = no-parking corridor
TRANSIT_BLOCK_M = 5        # within 5 m of a stop = blocks transit access
PILEUP_RADIUS_M = 10       # cluster radius
PILEUP_MIN_COUNT = 5       # >= 5 devices in a cluster = pile-up
IDLE_MOVE_TOLERANCE_M = 10 # same spot across snapshots within 10 m = idle/abandoned

# Cost model: TRANSPARENT scenario parameters, NOT official figures.
# Each value cites its basis; outputs are ranges (low/med/high), not estimates
# presented as fact. See brief/02_parking_impact.md for caveats.
COST_MODEL = {
    # Share of parked devices failing >=1 rule (PSU "Congested Sidewalks": 76%;
    # PBOT preliminary: ~72% non-compliant). Range brackets peer-city findings.
    "noncompliance_rate": {"low": 0.50, "med": 0.72, "high": 0.76},
    # Share of violations that are severe ADA/access obstructions (~12%, PBOT).
    "severe_violation_share": 0.12,
    # Fraction of violations that actually get cited/enforced (unknown; scenario).
    "enforced_fraction": {"low": 0.005, "med": 0.02, "high": 0.05},
    # Civil fine per device per offense (Ord. 20-O-1174, Sec. 150-401(b)).
    "fine_per_offense_usd": 1000,
    # Operator labor to retrieve/re-park a reported device (loaded $/device).
    "reposition_cost_usd": {"low": 3, "med": 6, "high": 12},
    # City cost to intake + dispatch a single 311/SeeClickFix complaint.
    "city_per_complaint_usd": {"low": 8, "med": 18, "high": 35},
    # City impound + storage + disposal labor per impounded device.
    "impound_cost_usd": {"low": 25, "med": 60, "high": 120},
}

# ---------------------------------------------------------------------------
# HTTP session helper
# ---------------------------------------------------------------------------
# Several sources (MARTA GTFS, ATLDOT ArcGIS) reject requests that lack a
# browser-like User-Agent (HTTP 403) or are flaky under load (HTTP 503). Use a
# shared session with a UA and automatic retries for all downloads.
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0 Safari/537.36 "
    "MARTA-first-last-mile-diagnostic/1.0"
)


def make_session(retries: int = 4, backoff: float = 1.5) -> requests.Session:
    """Return a requests.Session with a real User-Agent and retry/backoff."""
    session = requests.Session()
    session.headers.update({"User-Agent": USER_AGENT})
    if Retry is not None:
        retry = Retry(
            total=retries,
            connect=retries,
            read=retries,
            status=retries,
            backoff_factor=backoff,
            status_forcelist=(403, 429, 500, 502, 503, 504),
            allowed_methods=frozenset(["GET"]),
            raise_on_status=False,
        )
        adapter = HTTPAdapter(max_retries=retry)
        session.mount("https://", adapter)
        session.mount("http://", adapter)
    return session


def geojson_to_gdf(payload: dict):
    """Build a GeoDataFrame from a parsed GeoJSON FeatureCollection dict.

    Avoids passing a raw JSON string to geopandas.read_file (which would treat
    it as a file path). Returns an empty GeoDataFrame if there are no features.
    """
    import geopandas as gpd  # local import to keep config import light
    from shapely.geometry import shape

    features = payload.get("features", []) if isinstance(payload, dict) else []
    if not features:
        return gpd.GeoDataFrame(geometry=[], crs=WGS84)
    geoms = [shape(f["geometry"]) if f.get("geometry") else None for f in features]
    props = [f.get("properties", {}) or {} for f in features]
    return gpd.GeoDataFrame(props, geometry=geoms, crs=WGS84)
