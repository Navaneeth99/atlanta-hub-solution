"""04 - Fetch ATLDOT bicycle/scooter infrastructure (lanes) from ArcGIS REST.

Pulls the City of Atlanta bicycle routes layer (existing, funded, planned),
flags which segments are "protected" (the safest for scooter riders), and writes
a line layer used to judge whether home-to-station scooter paths are safe.

Outputs:
    data/raw/atldot_bike_routes.geojson
    data/processed/bike_lanes.geojson   (with `protected` boolean + `status`)

Run: python 04_fetch_bike_infrastructure.py
"""

from __future__ import annotations

import pandas as pd
import requests

import geopandas as gpd
import config as C

# This layer is large; request it in pages well under the 2000 maxRecordCount
# and give the (frequently overloaded) ATLDOT server a long timeout per page.
SESSION = C.make_session(retries=6, backoff=2.0)
PAGE_SIZE = 500
PAGE_TIMEOUT = 180

# Facility types treated as physically protected from car traffic.
PROTECTED_FACILITIES = {
    "Protected Bike Lane",
    "Buffered Bike Lane",
    "Cycle Track",
    "Multi-Use Path",
    "Two-Way Cycle Track",
    "Bike Boulevard",
}


def fetch_bike_routes() -> gpd.GeoDataFrame:
    """Page through the layer so each request is small enough to succeed.

    The ATLDOT ArcGIS endpoint returns 503 when asked for the whole layer at
    once. We fetch PAGE_SIZE features at a time via resultOffset until exhausted.
    """
    frames = []
    offset = 0
    while True:
        params = {
            "where": "1=1",
            "outFields": "FACTYPE1,SOURCE,NAME,ON_OFFROAD",
            "returnGeometry": "true",
            "outSR": "4326",
            "f": "geojson",
            "resultOffset": offset,
            "resultRecordCount": PAGE_SIZE,
            "orderByFields": "OBJECTID",
        }
        print(f"[04] Fetching bike routes offset={offset} (page size {PAGE_SIZE})")
        resp = SESSION.get(
            C.ATLDOT_BIKE_ROUTES_URL, params=params, timeout=PAGE_TIMEOUT
        )
        resp.raise_for_status()
        payload = resp.json()
        page = C.geojson_to_gdf(payload)
        if page.empty:
            break
        frames.append(page)
        # If the server signals more records, keep paging; else stop.
        if not payload.get("properties", {}).get("exceededTransferLimit") and len(
            page
        ) < PAGE_SIZE:
            break
        offset += PAGE_SIZE

    if not frames:
        return gpd.GeoDataFrame(geometry=[], crs=C.WGS84)
    gdf = gpd.GeoDataFrame(pd.concat(frames, ignore_index=True), crs=C.WGS84)
    (C.RAW_DIR / "atldot_bike_routes.geojson").write_text(gdf.to_json())
    return gdf


def main() -> None:
    try:
        gdf = fetch_bike_routes()
    except (requests.HTTPError, requests.ConnectionError, requests.Timeout) as exc:
        # Bike-lane data is optional; 06_analyze_gaps.py tolerates its absence.
        # Don't crash the pipeline when ATLDOT's server is down.
        raise SystemExit(
            "[04] ATLDOT ArcGIS server is unavailable right now "
            f"({type(exc).__name__}). Bike-lane safety data is OPTIONAL: you can "
            "continue with 05 -> 06 -> 07 and re-run 04 later when the server "
            "recovers. (Check https://gis.atlantaga.gov in a browser.)"
        )
    if gdf.empty:
        raise SystemExit("[04] Bike routes layer returned no features.")

    fac_col = "FACTYPE1" if "FACTYPE1" in gdf else None
    src_col = "SOURCE" if "SOURCE" in gdf else None

    gdf["facility"] = gdf[fac_col] if fac_col else "Unknown"
    gdf["status"] = gdf[src_col] if src_col else "Unknown"
    gdf["protected"] = gdf["facility"].isin(PROTECTED_FACILITIES)

    minx, miny, maxx, maxy = C.ATLANTA_BBOX
    gdf = gdf.cx[minx:maxx, miny:maxy]

    out = C.PROCESSED_DIR / "bike_lanes.geojson"
    keep = ["facility", "status", "protected", "geometry"]
    if "NAME" in gdf:
        keep.insert(0, "NAME")
    gdf[keep].to_file(out, driver="GeoJSON")

    existing = gdf[gdf["status"].astype(str).str.contains("Exist", case=False, na=False)]
    print(
        f"[04] Wrote {len(gdf)} bike route segments -> {out} "
        f"(existing={len(existing)}, protected={int(gdf['protected'].sum())})"
    )


if __name__ == "__main__":
    main()
