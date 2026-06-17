"""01 - Fetch MARTA GTFS and extract Atlanta stops + headways + route lines.

Downloads the MARTA static GTFS feed, extracts stop locations (flagging rail vs
bus), clips to the City of Atlanta bounding box, estimates per-stop weekday
headways, and writes an analysis-ready GeoJSON. Also builds polyline GeoJSONs
for rail and bus routes from shapes.txt so maps can overlay actual route geometry.

Outputs:
    data/raw/marta_gtfs.zip
    data/processed/marta_stops.geojson        (point layer: stop_id, name, mode, headway_min)
    data/processed/marta_routes_rail.geojson  (LineString layer: rail route lines)
    data/processed/marta_routes_bus.geojson   (LineString layer: bus route lines)

Run: python 01_fetch_marta_gtfs.py
"""

from __future__ import annotations

import io
import zipfile

import geopandas as gpd
import pandas as pd
import requests
from shapely.geometry import LineString

import config as C


def download_gtfs() -> zipfile.ZipFile:
    dest = C.RAW_DIR / "marta_gtfs.zip"
    if dest.exists():
        print(f"[01] Using cached GTFS at {dest}")
        return zipfile.ZipFile(dest)
    print(f"[01] Downloading MARTA GTFS from {C.MARTA_GTFS_URL}")
    resp = requests.get(C.MARTA_GTFS_URL, headers=C.HTTP_HEADERS, timeout=120)
    resp.raise_for_status()
    dest.write_bytes(resp.content)
    print(f"[01] Saved {len(resp.content) / 1e6:.1f} MB -> {dest}")
    return zipfile.ZipFile(io.BytesIO(resp.content))


def _read(zf: zipfile.ZipFile, name: str) -> pd.DataFrame:
    with zf.open(name) as fh:
        return pd.read_csv(fh)


def estimate_headways(zf: zipfile.ZipFile) -> pd.DataFrame:
    """Median headway (minutes) per stop on a representative weekday.

    Approach: pick the service_id with the most trips (typical weekday), count
    its trips per stop during the 6am-8pm window, then headway ~= window / trips.
    """
    stop_times = _read(zf, "stop_times.txt")
    trips = _read(zf, "trips.txt")

    # Most common service_id = representative weekday service.
    weekday_service = trips["service_id"].value_counts().idxmax()
    weekday_trips = set(trips.loc[trips["service_id"] == weekday_service, "trip_id"])

    st = stop_times[stop_times["trip_id"].isin(weekday_trips)].copy()
    # arrival_time can exceed 24:00:00; take the hour token defensively.
    st["hour"] = st["arrival_time"].astype(str).str.split(":").str[0]
    st = st[st["hour"].str.isdigit()]
    st["hour"] = st["hour"].astype(int)
    service_window = st[(st["hour"] >= 6) & (st["hour"] < 20)]

    trips_per_stop = (
        service_window.groupby("stop_id")["trip_id"].nunique().rename("trips_in_window")
    )
    window_minutes = 14 * 60
    headway = (window_minutes / trips_per_stop).rename("headway_min").round(1)
    return headway.reset_index()


def extract_route_lines(zf: zipfile.ZipFile, routes: pd.DataFrame,
                        trips: pd.DataFrame) -> dict[str, gpd.GeoDataFrame]:
    """Build LineString GeoDataFrames for rail and bus routes from shapes.txt.

    GTFS shapes.txt stores ordered lat/lon points for each shape_id. We join
    trips -> routes to classify each shape as rail (route_type 1/2) or bus (3).
    Returns {"rail": GeoDataFrame, "bus": GeoDataFrame}.
    """
    try:
        shapes = _read(zf, "shapes.txt")
    except KeyError:
        print("[01] shapes.txt not found in GTFS zip; route lines skipped.")
        return {}

    # shapes.txt columns: shape_id, shape_pt_lat, shape_pt_lon, shape_pt_sequence
    shapes = shapes.sort_values(["shape_id", "shape_pt_sequence"])

    # Map shape_id -> route_type via trips.txt
    shape_mode = (
        trips[["shape_id", "route_id"]]
        .drop_duplicates()
        .merge(routes[["route_id", "route_type"]], on="route_id")
        .groupby("shape_id")["route_type"]
        .agg(lambda x: 1 if any(t in (1, 2) for t in x) else 3)
    )

    # Build one LineString per shape_id
    lines, modes, shape_ids = [], [], []
    for shape_id, grp in shapes.groupby("shape_id"):
        coords = list(zip(grp["shape_pt_lon"], grp["shape_pt_lat"]))
        if len(coords) < 2:
            continue
        lines.append(LineString(coords))
        modes.append("rail" if shape_mode.get(shape_id, 3) in (1, 2) else "bus")
        shape_ids.append(shape_id)

    gdf = gpd.GeoDataFrame(
        {"shape_id": shape_ids, "mode": modes}, geometry=lines, crs=C.WGS84
    )
    # Clip to Atlanta bbox
    minx, miny, maxx, maxy = C.ATLANTA_BBOX
    gdf = gdf.cx[minx:maxx, miny:maxy]

    result = {}
    for mode in ("rail", "bus"):
        subset = gdf[gdf["mode"] == mode]
        if not subset.empty:
            result[mode] = subset
    return result


def main() -> None:
    zf = download_gtfs()

    stops = _read(zf, "stops.txt")
    routes = _read(zf, "routes.txt")
    trips = _read(zf, "trips.txt")
    stop_times = _read(zf, "stop_times.txt")

    # Map each stop to the route_type(s) serving it. GTFS route_type 1 = subway/
    # metro (MARTA rail), 0 = tram (streetcar), 3 = bus.
    st_routes = (
        stop_times[["trip_id", "stop_id"]]
        .merge(trips[["trip_id", "route_id"]], on="trip_id")
        .merge(routes[["route_id", "route_type"]], on="route_id")
    )
    mode_by_stop = st_routes.groupby("stop_id")["route_type"].agg(set)

    def classify(types: set) -> str:
        if 1 in types or 2 in types:
            return "rail"
        if 0 in types:
            return "streetcar"
        return "bus"

    stops = stops.copy()
    stops["mode"] = stops["stop_id"].map(
        lambda s: classify(mode_by_stop.get(s, set()))
    )

    headways = estimate_headways(zf)
    stops = stops.merge(headways, on="stop_id", how="left")

    gdf = gpd.GeoDataFrame(
        stops[["stop_id", "stop_name", "mode", "headway_min"]],
        geometry=gpd.points_from_xy(stops["stop_lon"], stops["stop_lat"]),
        crs=C.WGS84,
    )

    # Clip to Atlanta bounding box.
    minx, miny, maxx, maxy = C.ATLANTA_BBOX
    gdf = gdf.cx[minx:maxx, miny:maxy]

    out = C.PROCESSED_DIR / "marta_stops.geojson"
    gdf.to_file(out, driver="GeoJSON")
    print(
        f"[01] Wrote {len(gdf)} Atlanta-area stops -> {out} "
        f"(rail={sum(gdf['mode'] == 'rail')}, bus={sum(gdf['mode'] == 'bus')}, "
        f"streetcar={sum(gdf['mode'] == 'streetcar')})"
    )

    # Extract and save route lines from shapes.txt
    route_lines = extract_route_lines(zf, routes, trips)
    for mode, rdf in route_lines.items():
        rout = C.PROCESSED_DIR / f"marta_routes_{mode}.geojson"
        rdf.to_file(rout, driver="GeoJSON")
        print(f"[01] Wrote {len(rdf)} {mode} route shapes -> {rout}")


if __name__ == "__main__":
    main()
