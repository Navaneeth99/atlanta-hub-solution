"""00 - Fetch official MARTA Reach zone boundaries + build ATLDOT equity zones.

MARTA Reach zone polygons are NOT published as downloadable GIS files, but they
ARE served by the MARTA OpenTripPlanner (OTP) GraphQL endpoint that powers the
official trip planner at itsmarta.com/ride/planner.  Each Reach zone is encoded
as a GTFS-Flex 'stop area' whose geometry is a MultiPolygon attached to a dummy
stop in the route definition.

Discovery path (for reproducibility):
  1. Trip planner JS bundle lists `ReachLayer-Csf1ziVs.js` (modulepreload).
  2. That bundle queries: POST https://tracker.itsmarta.com/otp/routers/default/index/graphql
  3. Query: route(id) { stops { geometries { geoJson } } }
  4. Route IDs are MARTA:99301 … MARTA:99312 (GTFS route_id format).
  5. PRIMARY_FEED_ID = "MARTA" (confirmed from log-C0LpvK29.js).

ATLDOT equity zone boundaries are NOT published; approximate rectangles are
retained for that layer.

Outputs:
    data/processed/marta_reach_zones.geojson   ← accurate OTP polygons
    data/processed/atldot_equity_zones.geojson ← approximate rectangles

Run: python 00_build_zones.py
"""

from __future__ import annotations

import json

import geopandas as gpd
from shapely.geometry import box, shape

import config as C

# ---------------------------------------------------------------------------
# MARTA Reach - fetched from OTP GraphQL
# ---------------------------------------------------------------------------
OTP_URL = "https://tracker.itsmarta.com/otp/routers/default/index/graphql"
REACH_ROUTE_IDS = [f"MARTA:993{z:02d}" for z in range(1, 13)]

GQL_QUERY = """
query getReachZone($id: String!) {
  route(id: $id) {
    shortName
    longName
    color
    stops {
      gtfsId
      name
      geometries {
        geoJson
      }
    }
  }
}
"""

APPROXIMATE_PROVENANCE = (
    "Approximate polygon traced from official reference map; "
    "for relative overlay analysis only, not precise boundaries."
)

# Fallback approximate zones used if the OTP endpoint is unreachable
MARTA_REACH_ZONES_APPROX = [
    ("301", "West Atlanta",                   -84.430, 33.756, 0.030, 0.022),
    ("302", "Kirkwood / Candler Park",        -84.340, 33.766, 0.022, 0.016),
    ("303", "County Line",                    -84.510, 33.625, 0.030, 0.024),
    ("304", "Lakewood",                       -84.390, 33.700, 0.022, 0.018),
    ("305", "Oakley Industrial",              -84.560, 33.595, 0.034, 0.026),
    ("306", "Fulton Industrial",              -84.555, 33.760, 0.028, 0.040),
    ("307", "East Point",                     -84.440, 33.680, 0.024, 0.020),
    ("308", "Hillandale",                     -84.180, 33.690, 0.030, 0.024),
    ("309", "Candler-McAfee / Belvedere Park",-84.270, 33.725, 0.024, 0.020),
    ("310", "Cedar Grove",                    -84.260, 33.640, 0.028, 0.022),
    ("311", "Gresham Park",                   -84.320, 33.700, 0.022, 0.018),
    ("312", "North Fulton",                   -84.300, 34.050, 0.045, 0.045),
]

# ---------------------------------------------------------------------------
# ATLDOT equity zones - approximate only (no public GIS source)
# ---------------------------------------------------------------------------
ATLDOT_EQUITY_ZONES = [
    ("EZ1", "Southwest Atlanta (West End / Adamsville)", -84.450, 33.740, 0.040, 0.028),
    ("EZ2", "South / Southeast Atlanta",                 -84.380, 33.700, 0.038, 0.026),
    ("EZ3", "Northwest Atlanta (English Ave / Vine City)",-84.420, 33.770, 0.030, 0.022),
]


def fetch_reach_zones() -> gpd.GeoDataFrame:
    """Query MARTA OTP GraphQL for official Reach zone polygons.

    Each GTFS Reach route (99301-99312) has exactly one stop whose geometry is
    a MultiPolygon encoding the zone boundary.  Returns a GeoDataFrame with one
    row per zone.  Falls back to approximate boxes if the network is unavailable.
    """
    sess = C.make_session()
    features = []

    for route_id in REACH_ROUTE_IDS:
        try:
            resp = sess.post(
                OTP_URL,
                json={"query": GQL_QUERY, "variables": {"id": route_id}},
                timeout=30,
            )
            resp.raise_for_status()
            data = resp.json()
        except Exception as exc:
            print(f"[00] WARNING: OTP request failed for {route_id}: {exc}")
            continue

        route = data.get("data", {}).get("route")
        if not route:
            print(f"[00] WARNING: No route data returned for {route_id}")
            continue

        zone_num = route.get("shortName", route_id.split(":")[-1].lstrip("9"))
        long_name = route.get("longName", "")
        color = route.get("color") or "08608f"

        for stop in route.get("stops") or []:
            geo_json = (stop.get("geometries") or {}).get("geoJson")
            if geo_json and geo_json.get("type") in ("Polygon", "MultiPolygon"):
                features.append({
                    "zone_id": zone_num,
                    "name": long_name,
                    "gtfsId": stop.get("gtfsId", ""),
                    "color": f"#{color}",
                    "provenance": "Official MARTA OTP GraphQL (tracker.itsmarta.com)",
                    "accuracy": "official",
                    "geometry": shape(geo_json),
                })
                break  # only the zone polygon stop per route

    if features:
        print(f"[00] Fetched {len(features)} Reach zone polygons from OTP API")
        return gpd.GeoDataFrame(features, crs=C.WGS84)

    # ---------- fallback ----------
    print("[00] OTP API unavailable - using approximate bounding boxes")
    rows = []
    for zone_id, name, lon, lat, hw, hh in MARTA_REACH_ZONES_APPROX:
        rows.append({
            "zone_id": zone_id,
            "name": name,
            "color": "#08608f",
            "provenance": APPROXIMATE_PROVENANCE,
            "accuracy": "approximate",
            "geometry": box(lon - hw, lat - hh, lon + hw, lat + hh),
        })
    return gpd.GeoDataFrame(rows, crs=C.WGS84)


def build_equity_zones() -> gpd.GeoDataFrame:
    rows = []
    for zone_id, name, lon, lat, hw, hh in ATLDOT_EQUITY_ZONES:
        rows.append({
            "zone_id": zone_id,
            "name": name,
            "kind": "atldot_equity",
            "provenance": APPROXIMATE_PROVENANCE,
            "accuracy": "approximate",
            "geometry": box(lon - hw, lat - hh, lon + hw, lat + hh),
        })
    return gpd.GeoDataFrame(rows, crs=C.WGS84)


def main() -> None:
    reach = fetch_reach_zones()
    reach_out = C.PROCESSED_DIR / "marta_reach_zones.geojson"
    reach.to_file(reach_out, driver="GeoJSON")
    accuracy = reach["accuracy"].iloc[0] if len(reach) else "n/a"
    print(f"[00] Wrote {len(reach)} MARTA Reach zones [{accuracy}] -> {reach_out}")

    equity = build_equity_zones()
    equity_out = C.PROCESSED_DIR / "atldot_equity_zones.geojson"
    equity.to_file(equity_out, driver="GeoJSON")
    print(f"[00] Wrote {len(equity)} ATLDOT equity zones -> {equity_out}")


if __name__ == "__main__":
    main()
