"""08 - Fetch geometry used to flag proxy improper-parking violations.

Builds four Atlanta context layers used by script 10 to detect scooters parked
where they should not be:

  - parks      (ATLDOT layer 26)  -> parking inside a park is a clear violation
  - trails     (ATLDOT layer 32)  -> MultiuseTrails incl. BeltLine no-parking corridor
  - buildings  (ATLDOT layer 10)  -> on a footprint = entrance/sidewalk-obstruction proxy
  - transit    (LOCAL marta_stops.geojson from script 01) -> blocking a stop

Robustness notes:
  * The ATLDOT `dpcd` MapServer query engine is frequently overloaded: its
    metadata responds instantly but `/query` calls time out or 503. Each remote
    layer is therefore fetched INDEPENDENTLY - a failure on one (e.g. the huge
    Building Footprints layer) never discards the layers that already succeeded.
  * The transit layer is built from the GTFS stops we already downloaded
    (data/processed/marta_stops.geojson), so it needs NO network call.
  * This whole module is OPTIONAL: script 10 still runs its cost model on
    literature compliance rates if every remote layer is unavailable.

Outputs (only those that succeed):
    data/processed/parking_context_parks.geojson
    data/processed/parking_context_trails.geojson
    data/processed/parking_context_buildings.geojson
    data/processed/parking_context_transit.geojson

Run: python 08_fetch_parking_context.py
"""

from __future__ import annotations

import pandas as pd
import requests

import geopandas as gpd
import config as C

SESSION = C.make_session(retries=5, backoff=2.0)
PAGE_TIMEOUT = 120


def fetch_layer(layer_id: int, label: str, page_size: int) -> gpd.GeoDataFrame:
    """Page through one ArcGIS layer, clipped to the Atlanta bbox.

    Raises on network/HTTP failure so the caller can isolate per-layer errors.
    """
    url = f"{C.OPENDATA_BASE}/{layer_id}/query"
    minx, miny, maxx, maxy = C.ATLANTA_BBOX
    frames = []
    offset = 0
    while True:
        params = {
            "where": "1=1",
            "geometry": f"{minx},{miny},{maxx},{maxy}",
            "geometryType": "esriGeometryEnvelope",
            "inSR": "4326",
            "spatialRel": "esriSpatialRelIntersects",
            "outFields": "*",
            "returnGeometry": "true",
            "outSR": "4326",
            "f": "geojson",
            "resultOffset": offset,
            "resultRecordCount": page_size,
            "orderByFields": "OBJECTID",
        }
        print(f"[08] {label}: fetching offset={offset}")
        resp = SESSION.get(url, params=params, timeout=PAGE_TIMEOUT)
        resp.raise_for_status()
        payload = resp.json()
        page = C.geojson_to_gdf(payload)
        if page.empty:
            break
        frames.append(page)
        exceeded = payload.get("properties", {}).get("exceededTransferLimit")
        if not exceeded and len(page) < page_size:
            break
        offset += page_size

    if not frames:
        return gpd.GeoDataFrame(geometry=[], crs=C.WGS84)
    return gpd.GeoDataFrame(pd.concat(frames, ignore_index=True), crs=C.WGS84)


def try_remote_layer(key: str, fname: str, page_size: int) -> str:
    """Fetch one remote layer best-effort. Returns a status string for the summary."""
    try:
        gdf = fetch_layer(C.OPENDATA_LAYERS[key], key, page_size)
    except (requests.HTTPError, requests.ConnectionError, requests.Timeout) as exc:
        print(f"[08] {key}: SKIPPED - host unavailable ({type(exc).__name__}).")
        return f"{key}: skipped ({type(exc).__name__})"
    except Exception as exc:  # noqa: BLE001 - keep one bad layer from killing the run
        print(f"[08] {key}: SKIPPED - {type(exc).__name__}: {exc}")
        return f"{key}: skipped ({type(exc).__name__})"

    if gdf.empty:
        print(f"[08] {key}: 0 features returned.")
        return f"{key}: 0 features"
    out = C.PROCESSED_DIR / fname
    gdf.to_file(out, driver="GeoJSON")
    print(f"[08] {key}: wrote {len(gdf)} features -> {out.name}")
    return f"{key}: {len(gdf)} features"


def build_transit_from_gtfs() -> str:
    """Derive the transit context from the local GTFS stops (no network)."""
    stops_path = C.PROCESSED_DIR / "marta_stops.geojson"
    if not stops_path.exists():
        print("[08] transit: marta_stops.geojson not found - run 01 first.")
        return "transit: missing (run 01)"
    stops = gpd.read_file(stops_path)
    out = C.PROCESSED_DIR / "parking_context_transit.geojson"
    stops.to_file(out, driver="GeoJSON")
    print(f"[08] transit: wrote {len(stops)} GTFS stops -> {out.name} (local, no fetch)")
    return f"transit: {len(stops)} GTFS stops (local)"


def main() -> None:
    summary = []
    # Transit first: always available locally, the most useful blocking proxy.
    summary.append(build_transit_from_gtfs())

    # Small polygon/line layers next: most likely to succeed on the flaky host.
    summary.append(try_remote_layer("parks", "parking_context_parks.geojson", 1000))
    summary.append(try_remote_layer("trails", "parking_context_trails.geojson", 1000))

    # Building Footprints last: by far the heaviest layer and the WEAKEST proxy
    # (Atlanta rules allow parking against a building if 5 ft clearance remains),
    # so its failure must never block the others.
    summary.append(
        try_remote_layer("buildings", "parking_context_buildings.geojson", 500)
    )

    print("\n[08] Context summary:")
    for line in summary:
        print(f"      - {line}")
    print(
        "[08] Done. Any 'skipped' layers are optional; run 10 now - it uses the\n"
        "      transit + park + trail layers that succeeded and falls back to\n"
        "      literature rates for the rest."
    )


if __name__ == "__main__":
    main()
