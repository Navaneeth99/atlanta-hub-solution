"""03 - Snapshot Bird + Lime e-scooter locations from public GBFS feeds.

Follows each operator's gbfs.json discovery document to the free_bike_status
feed, captures every vehicle's location (available + disabled), clips to the
Atlanta bbox, and writes timestamped snapshots.

Fields retained per vehicle:
    operator, lat, lon, vehicle_type_id
    last_reported        Unix timestamp the device last phoned home
    is_disabled          operator-marked out of service
    is_reserved          currently reserved by a rider
    current_range_meters battery range remaining (meters)
    snapshot_ts          Unix timestamp when THIS snapshot was taken

Outputs:
    data/raw/gbfs/<operator>_<YYYYMMDD_HHMM>.json           (raw feed)
    data/processed/scooters_<YYYYMMDD_HHMM>.geojson         (available only)
    data/processed/scooters_disabled_<YYYYMMDD_HHMM>.geojson (disabled only)
    data/processed/scooters_latest.geojson                   (latest available)
    data/processed/scooters_disabled_latest.geojson          (latest disabled)

Run repeatedly across time windows:
    python 03_fetch_scooter_gbfs.py
    python 03_fetch_scooter_gbfs.py --label weekday_am
"""

from __future__ import annotations

import argparse
import json
import time
from datetime import datetime

import geopandas as gpd
import pandas as pd
import requests

import config as C

# Columns to retain from the raw GBFS vehicle objects (all optional — only
# kept when present so the script works across GBFS v2 and v3 feeds).
KEEP_COLS = [
    "bike_id", "operator", "lat", "lon", "vehicle_type_id",
    "last_reported", "is_disabled", "is_reserved", "current_range_meters",
    "snapshot_ts",
]

# GPS noise tolerance: two positions within this many meters are treated as
# "same spot" so minor GPS jitter doesn't look like a trip.
POSITION_NOISE_M = 20


def discover_free_bike_url(gbfs_url: str) -> str | None:
    """Resolve the free_bike_status (or vehicle_status) feed URL from gbfs.json."""
    resp = requests.get(gbfs_url, timeout=30)
    resp.raise_for_status()
    data = resp.json()
    # GBFS nests feeds under data -> <lang> -> feeds, or data -> feeds.
    feeds_container = data.get("data", {})
    if "feeds" in feeds_container:
        feeds = feeds_container["feeds"]
    else:
        # language-keyed (e.g. {"en": {"feeds": [...]}})
        first_lang = next(iter(feeds_container.values()), {})
        feeds = first_lang.get("feeds", [])
    wanted = {"free_bike_status", "vehicle_status"}
    for feed in feeds:
        if feed.get("name") in wanted:
            return feed.get("url")
    return None


def fetch_operator(
    operator: str, gbfs_url: str, stamp: str, snapshot_ts: int
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Fetch one operator's feed. Returns (available_df, disabled_df)."""
    try:
        feed_url = discover_free_bike_url(gbfs_url)
        if not feed_url:
            print(f"[03] {operator}: no free_bike_status feed found in {gbfs_url}")
            return pd.DataFrame(), pd.DataFrame()
        resp = requests.get(feed_url, timeout=30)
        resp.raise_for_status()
        payload = resp.json()
    except requests.RequestException as exc:
        print(f"[03] {operator}: request failed ({exc}). Skipping.")
        return pd.DataFrame(), pd.DataFrame()

    gbfs_dir = C.RAW_DIR / "gbfs"
    gbfs_dir.mkdir(exist_ok=True)
    (gbfs_dir / f"{operator}_{stamp}.json").write_text(json.dumps(payload))

    bikes = payload.get("data", {}).get("bikes", [])
    if not bikes:
        print(f"[03] {operator}: feed returned 0 vehicles at {stamp}")
        return pd.DataFrame(), pd.DataFrame()

    df = pd.DataFrame(bikes)
    df = df.dropna(subset=["lat", "lon"])
    df["operator"] = operator
    df["snapshot_ts"] = snapshot_ts

    # Split into disabled vs available (exclude reserved from available).
    disabled_mask = df.get("is_disabled", pd.Series(False, index=df.index)) == True  # noqa: E712
    reserved_mask = df.get("is_reserved", pd.Series(False, index=df.index)) == True   # noqa: E712

    disabled_df = df[disabled_mask].copy()
    available_df = df[~disabled_mask & ~reserved_mask].copy()

    cols = [c for c in KEEP_COLS if c in df.columns]
    print(
        f"[03] {operator}: {len(available_df)} available, "
        f"{len(disabled_df)} disabled at {stamp}"
    )
    return available_df[cols], disabled_df[cols]


def compute_last_moved(current_gdf: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
    """Add last_moved_ts and hours_since_moved to current_gdf.

    Scans all previously saved timestamped snapshots in data/processed/, orders
    them chronologically, then for each bike_id finds the most recent snapshot
    where its position changed by more than POSITION_NOISE_M meters vs the
    prior snapshot. That snapshot's timestamp = approximate last-ridden time.

    Requires bike_id to be present in the snapshots. Falls back gracefully if
    fewer than 2 snapshots exist.
    """
    import glob
    from math import radians, cos, sin, asin, sqrt

    def haversine_m(lat1, lon1, lat2, lon2) -> float:
        R = 6_371_000
        φ1, φ2 = radians(lat1), radians(lat2)
        dφ = radians(lat2 - lat1)
        dλ = radians(lon2 - lon1)
        a = sin(dφ / 2) ** 2 + cos(φ1) * cos(φ2) * sin(dλ / 2) ** 2
        return 2 * R * asin(sqrt(a))

    pattern = str(C.PROCESSED_DIR / "scooters_2*.geojson")
    snap_paths = sorted(glob.glob(pattern))  # chronological by filename

    if len(snap_paths) < 2:
        print("[03] last_moved: only 1 snapshot found — need >=2 to detect movement.")
        current_gdf["last_moved_ts"] = None
        current_gdf["hours_since_moved"] = None
        current_gdf["last_moved_utc"] = None
        return current_gdf

    # Load all snapshots keeping only position + id columns.
    frames = []
    for path in snap_paths:
        try:
            gdf = gpd.read_file(path)
            if "bike_id" not in gdf.columns:
                continue
            ts_col = "snapshot_ts" if "snapshot_ts" in gdf.columns else None
            keep = ["bike_id", "lat", "lon"]
            if ts_col:
                keep.append(ts_col)
            gdf = gdf[[c for c in keep if c in gdf.columns]].copy()
            if ts_col is None:
                # Derive timestamp from filename e.g. scooters_20260615_1812.geojson
                import re
                m = re.search(r"scooters_(\d{8}_\d{4})", path)
                if m:
                    from datetime import datetime
                    gdf["snapshot_ts"] = int(
                        datetime.strptime(m.group(1), "%Y%m%d_%H%M").timestamp()
                    )
                else:
                    continue
            frames.append(gdf)
        except Exception:
            continue

    if len(frames) < 2:
        print("[03] last_moved: could not parse >=2 snapshots with bike_id.")
        current_gdf["last_moved_ts"] = None
        current_gdf["hours_since_moved"] = None
        current_gdf["last_moved_utc"] = None
        return current_gdf

    history = pd.concat(frames, ignore_index=True).sort_values("snapshot_ts")

    # For each bike_id, find the latest snapshot_ts where position changed
    # vs the immediately preceding snapshot of that device.
    last_moved: dict[str, float] = {}
    for bike_id, grp in history.groupby("bike_id"):
        grp = grp.sort_values("snapshot_ts").reset_index(drop=True)
        for i in range(len(grp) - 1, 0, -1):  # scan newest → oldest
            r_cur = grp.iloc[i]
            r_prv = grp.iloc[i - 1]
            dist = haversine_m(
                float(r_prv["lat"]), float(r_prv["lon"]),
                float(r_cur["lat"]), float(r_cur["lon"]),
            )
            if dist > POSITION_NOISE_M:
                last_moved[str(bike_id)] = float(r_cur["snapshot_ts"])
                break

    if not last_moved:
        print("[03] last_moved: no position changes detected across snapshots.")
        current_gdf["last_moved_ts"] = None
        current_gdf["hours_since_moved"] = None
        current_gdf["last_moved_utc"] = None
        return current_gdf

    now_ts = float(current_gdf["snapshot_ts"].max())
    moved_series = current_gdf["bike_id"].astype(str).map(last_moved)
    current_gdf["last_moved_ts"] = moved_series
    current_gdf["hours_since_moved"] = (
        (now_ts - moved_series) / 3600
    ).round(2)
    current_gdf["last_moved_utc"] = pd.to_datetime(
        moved_series, unit="s", utc=True, errors="coerce"
    ).dt.strftime("%Y-%m-%d %H:%M UTC")

    n_matched = moved_series.notna().sum()
    print(
        f"[03] last_moved: matched {n_matched}/{len(current_gdf)} devices "
        f"across {len(frames)} snapshots."
    )
    return current_gdf


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--label",
        choices=C.GBFS_SAMPLE_WINDOWS,
        default=None,
        help="Optional sampling-window tag added to the filename.",
    )
    args = parser.parse_args()

    snapshot_ts = int(time.time())
    stamp = datetime.now().strftime("%Y%m%d_%H%M")
    if args.label:
        stamp = f"{stamp}_{args.label}"

    avail_frames, disabled_frames = [], []
    for op, url in C.GBFS_FEEDS.items():
        av, dis = fetch_operator(op, url, stamp, snapshot_ts)
        if not av.empty:
            avail_frames.append(av)
        if not dis.empty:
            disabled_frames.append(dis)

    if not avail_frames:
        raise SystemExit("[03] No available vehicles fetched from any operator.")

    minx, miny, maxx, maxy = C.ATLANTA_BBOX

    def to_gdf(frames: list[pd.DataFrame]) -> gpd.GeoDataFrame:
        df = pd.concat(frames, ignore_index=True)
        # Compute human-readable staleness columns while we have snapshot_ts.
        if "last_reported" in df.columns and "snapshot_ts" in df.columns:
            df["hours_since_reported"] = (
                (df["snapshot_ts"] - df["last_reported"]) / 3600
            ).round(2)
            df["last_reported_utc"] = pd.to_datetime(
                df["last_reported"], unit="s", utc=True
            ).dt.strftime("%Y-%m-%d %H:%M UTC")
        gdf = gpd.GeoDataFrame(
            df, geometry=gpd.points_from_xy(df["lon"], df["lat"]), crs=C.WGS84
        )
        return gdf.cx[minx:maxx, miny:maxy]

    gdf = to_gdf(avail_frames)
    gdf = compute_last_moved(gdf)
    snap = C.PROCESSED_DIR / f"scooters_{stamp}.geojson"
    gdf.to_file(snap, driver="GeoJSON")
    gdf.to_file(C.PROCESSED_DIR / "scooters_latest.geojson", driver="GeoJSON")
    print(f"[03] Wrote {len(gdf)} available scooters -> {snap}")

    if disabled_frames:
        dis_gdf = to_gdf(disabled_frames)
        dsnap = C.PROCESSED_DIR / f"scooters_disabled_{stamp}.geojson"
        dis_gdf.to_file(dsnap, driver="GeoJSON")
        dis_gdf.to_file(
            C.PROCESSED_DIR / "scooters_disabled_latest.geojson", driver="GeoJSON"
        )
        print(f"[03] Wrote {len(dis_gdf)} disabled scooters -> {dsnap}")


if __name__ == "__main__":
    main()
