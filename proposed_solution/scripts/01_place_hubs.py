"""
01_place_hubs.py — Hub Placement Optimizer for Atlanta First/Last-Mile Solution.

Pipeline:
  1. Load MARTA stops (bus + rail) and Atlanta census tracts.
  2. Fetch or load bicycle lane data (ARC FeatureServer → OSM Overpass fallback).
     Primary source: ARC Regional Active Transportation Inventory 2025
       - Existing facilities (protected/unprotected lanes, greenways, trails)
       - Programmed/funded facilities (will become existing in coming years)
  3. Build a population-weighted grid over Atlanta.
  4. Score every MARTA stop as a candidate hub:
       - distance to nearest bike lane (lower = better)
       - population coverage within WALK_10MIN_M (800 m)
       - income-equity bonus for Q1/Q2 tracts
  5. Run a greedy max-coverage algorithm:
       at each step, pick the candidate that maximises newly covered
       population until TARGET_COVERAGE (95 %) is reached.
  6. Export:
       outputs/hub_sites.geojson   — final hub locations + metadata
       outputs/tables/hub_summary.csv
       outputs/tables/coverage_comparison.csv

Run from project root:
    python scripts/01_place_hubs.py
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path
from typing import Optional

import numpy as np
import pandas as pd
import geopandas as gpd
import requests
from shapely.geometry import LineString, MultiLineString, Point
from shapely.ops import nearest_points

# ---------------------------------------------------------------------------
# Fast nearest-neighbour helpers (pure numpy, no scipy required)
# ---------------------------------------------------------------------------

class _NNTree:
    """Minimal nearest-neighbour helper using pure numpy (no scipy required)."""

    def __init__(self, points: np.ndarray):
        """points: (N, 2) array of [x, y] in a projected CRS (metres)."""
        self._pts = np.asarray(points, dtype=np.float64)

    def query(self, xy: np.ndarray, chunk: int | None = None) -> tuple[np.ndarray, np.ndarray]:
        """
        Nearest-neighbour query for M query points.
        Processes in chunks sized to cap peak memory (~16 MiB per batch).
        Returns (distances, indices), each shape (M,).
        """
        xy  = np.asarray(xy, dtype=np.float64)
        M   = len(xy)
        n_pts = len(self._pts)
        if chunk is None:
            # diff array shape (B, N, 2) float64 — keep under ~16 MiB
            budget = 16 * 1024 * 1024
            chunk = max(1, min(M, budget // max(8 * 2 * n_pts, 1)))
        dists = np.empty(M)
        idxs  = np.empty(M, dtype=int)
        for start in range(0, M, chunk):
            end  = min(start + chunk, M)
            diff = self._pts[None, :, :] - xy[start:end, None, :]  # (B, N, 2)
            sq   = (diff ** 2).sum(axis=2)                          # (B, N)
            best = sq.argmin(axis=1)                                 # (B,)
            dists[start:end] = np.sqrt(sq[np.arange(end - start), best])
            idxs[start:end]  = best
        return dists, idxs

    def query_ball_point(self, xy: np.ndarray, r: float) -> np.ndarray:
        """Return indices of all stored points within radius r of a single point xy (2,)."""
        q = np.asarray(xy, dtype=np.float64)
        r2 = r * r
        hits: list[int] = []
        chunk = max(1, (16 * 1024 * 1024) // max(8 * 2, 1))
        for start in range(0, len(self._pts), chunk):
            end = min(start + chunk, len(self._pts))
            diff = self._pts[start:end] - q
            local = np.where((diff ** 2).sum(axis=1) <= r2)[0]
            hits.extend((local + start).tolist())
        return np.asarray(hits, dtype=int)

# Make sure our config is importable regardless of cwd
sys.path.insert(0, str(Path(__file__).resolve().parent))
import config as C

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _http_session() -> requests.Session:
    """Returns a requests Session with browser-like UA and retry logic."""
    from requests.adapters import HTTPAdapter
    try:
        from urllib3.util.retry import Retry
        retry = Retry(total=4, backoff_factor=1.5,
                      status_forcelist=[429, 500, 502, 503, 504])
    except Exception:
        retry = None

    s = requests.Session()
    s.headers["User-Agent"] = (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 Atlanta-Hub-Planner/1.0"
    )
    if retry:
        adapter = HTTPAdapter(max_retries=retry)
        s.mount("https://", adapter)
        s.mount("http://", adapter)
    return s


SESSION = _http_session()


def _dedupe_columns(gdf: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
    """Drop duplicate column names (GeoJSON export requires unique names)."""
    if not gdf.columns.duplicated().any():
        return gdf
    dupes = gdf.columns[gdf.columns.duplicated()].unique().tolist()
    print(f"  [warn] Dropping duplicate columns: {dupes}")
    return gdf.loc[:, ~gdf.columns.duplicated()]


def _unique_xy(points: np.ndarray, tol_m: float = 5.0) -> np.ndarray:
    """Remove near-duplicate [x, y] rows."""
    if len(points) == 0:
        return points
    kept: list[np.ndarray] = []
    for pt in points:
        if not any(np.linalg.norm(pt - k) < tol_m for k in kept):
            kept.append(pt)
    return np.asarray(kept, dtype=np.float64)


# ---------------------------------------------------------------------------
# 1. Bike lane data
# ---------------------------------------------------------------------------

# ARC facility-type code → label mapping
# Layer 110 (Existing_Facilities): Facility_type field
_ARC_EXISTING_TYPES = {
    "1": "Unprotected Bike Lane",
    "2": "Protected Bike Lane",
    "3": "Multi-Use Trail (Greenway)",
    "4": "Multi-Use Trail (Sidepath)",
    "5": "Park Trail",
}
# Layer 89 (Programmed Facilities): FacilType field — different code ordering!
_ARC_PROGRAMMED_TYPES = {
    "1": "Multi-Use Trail (Greenway)",
    "2": "Multi-Use Trail (Sidepath)",
    "3": "Unprotected Bike Lane",
    "4": "Protected Bike Lane",
    "5": "Park Trail",
}
_ARC_PROTECTED = {
    "Protected Bike Lane",
    "Multi-Use Trail (Greenway)",
    "Multi-Use Trail (Sidepath)",
}

# Atlanta bbox as ArcGIS envelope JSON (WGS84)
_ATL_ENVELOPE = (
    '{"xmin":-84.55,"ymin":33.64,"xmax":-84.28,"ymax":33.89,'
    '"spatialReference":{"wkid":4326}}'
)


def _fetch_arc_layer(
    url: str,
    type_field: str,
    type_map: dict[str, str],
    status_label: str,
) -> Optional[gpd.GeoDataFrame]:
    """
    Paginate through an ArcGIS FeatureServer query endpoint and return a
    GeoDataFrame with normalised columns: facility, status, protected, geometry.
    """
    from shapely.geometry import shape as _shape

    frames, offset, page_size = [], 0, 2000
    try:
        while True:
            params = {
                "where":            "1=1",
                "geometry":         _ATL_ENVELOPE,
                "geometryType":     "esriGeometryEnvelope",
                "inSR":             "4326",
                "spatialRel":       "esriSpatialRelIntersects",
                "outFields":        f"OBJECTID,{type_field},Name",
                "returnGeometry":   "true",
                "outSR":            "4326",
                "f":                "geojson",
                "resultOffset":     offset,
                "resultRecordCount": page_size,
                "orderByFields":    "OBJECTID",
            }
            r = SESSION.get(url, params=params, timeout=120)
            r.raise_for_status()
            payload = r.json()
            feats = payload.get("features", [])
            if not feats:
                break
            geoms = [_shape(f["geometry"]) if f.get("geometry") else None for f in feats]
            props = [f.get("properties", {}) or {} for f in feats]
            page = gpd.GeoDataFrame(props, geometry=geoms, crs=C.WGS84)
            frames.append(page)
            # ArcGIS signals more pages via exceededTransferLimit
            exceeded = payload.get("properties", {}).get("exceededTransferLimit", False)
            if not exceeded and len(feats) < page_size:
                break
            offset += page_size
            print(f"    [bike] ARC {status_label}: fetched {offset} records so far …")

        if not frames:
            return None
        gdf = gpd.GeoDataFrame(pd.concat(frames, ignore_index=True), crs=C.WGS84)
        gdf = gdf[gdf.geometry.notna() & ~gdf.geometry.is_empty].copy()

        # Normalise facility type
        raw_type = gdf.get(type_field, pd.Series([""] * len(gdf))).astype(str).str.strip()
        gdf["facility"] = raw_type.map(type_map).fillna("Other")
        gdf["status"]   = status_label
        gdf["protected"] = gdf["facility"].isin(_ARC_PROTECTED)

        return gdf[["facility", "status", "protected", "geometry"]]
    except Exception as exc:
        print(f"  [bike] ARC {status_label} failed: {exc}")
        return None


def _load_arc_bike_lanes() -> Optional[gpd.GeoDataFrame]:
    """
    Fetch bike/ped/trail infrastructure from the ARC Regional Active
    Transportation Inventory 2025 (Oct 2025 snapshot).

    Retrieves both existing facilities and programmed/funded facilities
    (those that have secured funding and will become existing soon).
    """
    print("  [bike] Fetching ARC existing facilities …")
    existing = _fetch_arc_layer(
        C.ARC_EXISTING_URL,
        type_field="Facility_type",
        type_map=_ARC_EXISTING_TYPES,
        status_label="Existing",
    )

    print("  [bike] Fetching ARC programmed (funded) facilities …")
    programmed = _fetch_arc_layer(
        C.ARC_PROGRAMMED_URL,
        type_field="FacilType",
        type_map=_ARC_PROGRAMMED_TYPES,
        status_label="Programmed",
    )

    parts = [df for df in (existing, programmed) if df is not None and not df.empty]
    if not parts:
        return None

    combined = gpd.GeoDataFrame(pd.concat(parts, ignore_index=True), crs=C.WGS84)
    n_exist = len(existing) if existing is not None else 0
    n_prog  = len(programmed) if programmed is not None else 0
    print(f"  [bike] ARC: {n_exist} existing + {n_prog} programmed = {len(combined)} total segments")
    return combined


def _load_osm_bike_lanes() -> Optional[gpd.GeoDataFrame]:
    """
    Fallback: fetch bike paths from OpenStreetMap via Overpass API.
    Fully self-contained — no C.* references, no config dependency.
    """
    _URL   = "https://overpass-api.de/api/interpreter"
    _BBOX  = "33.64,-84.55,33.89,-84.28"   # Atlanta south,west,north,east
    _QUERY = (
        "[out:json][timeout:90];"
        "("
        f'way["highway"="cycleway"]({_BBOX});'
        f'way["highway"="path"]["bicycle"="designated"]({_BBOX});'
        f'way["highway"="path"]["bicycle"="yes"]({_BBOX});'
        f'way["highway"="footway"]["bicycle"="yes"]({_BBOX});'
        f'way["cycleway"="track"]({_BBOX});'
        f'way["cycleway"="lane"]({_BBOX});'
        ");"
        "out body geom;"
    )
    print("  [bike] Trying OSM Overpass fallback …")
    try:
        r = SESSION.post(_URL, data={"data": _QUERY}, timeout=120)
        r.raise_for_status()
        elements = r.json().get("elements", [])
        rows = []
        for el in elements:
            if el.get("type") != "way" or "geometry" not in el:
                continue
            coords = [(n["lon"], n["lat"]) for n in el["geometry"]]
            if len(coords) < 2:
                continue
            tags = el.get("tags", {})
            rows.append({
                "facility": tags.get("highway", tags.get("cycleway", "cycleway")),
                "status":   "Existing",
                "protected": True,
                "geometry": LineString(coords),
            })
        if not rows:
            print("  [bike] OSM: no features returned")
            return None
        gdf = gpd.GeoDataFrame(rows, crs="EPSG:4326")
        print(f"  [bike] OSM: {len(gdf)} segments loaded")
        return gdf
    except Exception as exc:
        print(f"  [bike] OSM failed: {exc}")
        return None


def load_bike_lanes() -> Optional[gpd.GeoDataFrame]:
    """Load bike lanes: cached file → ARC FeatureServer → OSM Overpass → None."""
    if C.BIKE_LANES_FILE.exists():
        gdf = gpd.read_file(C.BIKE_LANES_FILE)
        print(f"  [bike] Loaded cached: {len(gdf)} segments")
        return gdf
    print("[bike] No cached bike lanes — fetching from ARC …")
    gdf = _load_arc_bike_lanes()
    if gdf is None or gdf.empty:
        print("  [bike] ARC fetch returned no data — trying OSM Overpass fallback …")
        gdf = _load_osm_bike_lanes()
    if gdf is not None and not gdf.empty:
        gdf.to_file(C.BIKE_LANES_FILE, driver="GeoJSON")
        print(f"  [bike] Saved to {C.BIKE_LANES_FILE}")
    else:
        print("  [bike] WARNING: no bike lane data — proximity filter skipped")
    return gdf


# ---------------------------------------------------------------------------
# 2. Population grid
# ---------------------------------------------------------------------------

def build_population_grid(
    tracts: gpd.GeoDataFrame,
    spacing_m: float = C.GRID_SPACING_M,
) -> np.ndarray:
    """
    Create a regular grid of sample points over Atlanta and assign each
    a population weight proportional to the overlapping tract's population
    divided by the number of grid points in that tract.

    Returns ndarray of shape (N, 3): [x_m, y_m, weight].
    """
    tracts_proj = tracts.to_crs(C.METRIC_CRS)

    # Atlanta bounding box in metric CRS
    minx, miny, maxx, maxy = tracts_proj.total_bounds
    xs = np.arange(minx, maxx, spacing_m)
    ys = np.arange(miny, maxy, spacing_m)
    XX, YY = np.meshgrid(xs, ys)
    grid_x = XX.ravel()
    grid_y = YY.ravel()

    # Assign population via spatial join
    grid_gdf = gpd.GeoDataFrame(
        {"x": grid_x, "y": grid_y},
        geometry=gpd.points_from_xy(grid_x, grid_y),
        crs=C.METRIC_CRS,
    )

    # Ensure population column
    pop_col = None
    for col in ("population_total", "pop_total", "total_pop", "B01003_001E"):
        if col in tracts_proj.columns:
            pop_col = col
            break
    if pop_col is None:
        print("  [grid] WARNING: no population column found — using uniform weights")
        tracts_proj["_pop"] = 1.0
        pop_col = "_pop"

    tracts_proj["_pop_float"] = pd.to_numeric(tracts_proj[pop_col], errors="coerce").fillna(0)

    # Equity multiplier: weight Q1/Q1_low tracts 2× to prioritise underserved populations
    eq_col = None
    for col in ("income_quartile", "inc_quartile"):
        if col in tracts_proj.columns:
            eq_col = col
            break
    if eq_col:
        low_income_mask = tracts_proj[eq_col].astype(str).str.startswith(("Q1", "q1"))
        tracts_proj["_eq_mult"] = np.where(low_income_mask, 2.0, 1.0)
        tracts_proj["_pop_float"] *= tracts_proj["_eq_mult"]
        n_q1 = low_income_mask.sum()
        print(f"  [grid] Equity weighting: {n_q1} Q1 tracts weighted 2× (coverage prioritisation)")
    else:
        print("  [grid] No income quartile column — uniform population weights")

    joined = gpd.sjoin(grid_gdf, tracts_proj[["_pop_float", "geometry"]], how="left", predicate="within")
    # Drop duplicates from boundary-touching points; keep the first match
    joined = joined[~joined.index.duplicated(keep="first")]
    joined["_pop_float"] = joined["_pop_float"].fillna(0.0)

    # Count grid points per tract to distribute population evenly
    pts_per_tract = joined.groupby("index_right")["_pop_float"].transform("count")
    pts_per_tract = pts_per_tract.replace(0, 1)
    joined["weight"] = (joined["_pop_float"] / pts_per_tract).fillna(0.0)

    grid = np.column_stack([
        joined["x"].values,
        joined["y"].values,
        joined["weight"].fillna(0.0).values,
    ])
    total = grid[:, 2].sum()
    print(f"  [grid] {len(grid):,} sample points, total weight ≈ {total:,.0f}")
    return grid


# ---------------------------------------------------------------------------
# 3. Candidate hub generation
# ---------------------------------------------------------------------------

def build_candidates(
    stops: gpd.GeoDataFrame,
    bike_lanes: Optional[gpd.GeoDataFrame],
    tracts: Optional[gpd.GeoDataFrame] = None,
) -> gpd.GeoDataFrame:
    """
    Generate candidate hub locations from MARTA stops.

    Scoring (lower is better for each component):
    - bike_dist_m: distance to nearest bike lane segment
    - is_rail:     rail stations get a priority bonus
    - stop_type:   annotated from stop data

    Returns projected GeoDataFrame in METRIC_CRS with columns:
    stop_id, stop_name, stop_type, bike_dist_m, is_rail, geometry
    """
    stops_proj = stops.to_crs(C.METRIC_CRS).copy()

    # Detect rail vs bus
    name_col = None
    for c in ("stop_name", "name", "stop_desc", "NAME"):
        if c in stops_proj.columns:
            name_col = c
            break

    id_col = None
    for c in ("stop_id", "id", "OBJECTID"):
        if c in stops_proj.columns:
            id_col = c
            break

    # Route_type: 1=subway/metro, 0=tram, 2=rail, 3=bus
    type_col = None
    for c in ("route_type", "stop_route_type", "type"):
        if c in stops_proj.columns:
            type_col = c
            break

    stops_proj["stop_id"] = (
        stops_proj[id_col].astype(str) if id_col else stops_proj.index.astype(str)
    )
    stops_proj["stop_name"] = (
        stops_proj[name_col].astype(str) if name_col else "Stop"
    )

    # Prefer the explicit `mode` column produced by 01_fetch_marta_gtfs.py
    if "mode" in stops_proj.columns:
        stops_proj["is_rail"] = stops_proj["mode"].astype(str).str.lower().isin(
            ["rail", "subway", "metro", "tram"]
        )
    elif type_col:
        stops_proj["is_rail"] = pd.to_numeric(
            stops_proj[type_col], errors="coerce"
        ).isin([0, 1, 2]).fillna(False)
    else:
        stops_proj["is_rail"] = stops_proj["stop_name"].str.upper().str.contains(
            "STATION|RAIL|METRO", na=False
        )

    # Distance to nearest bike lane (exact geometry distance via spatial join)
    lanes_proj = None
    if bike_lanes is not None and not bike_lanes.empty:
        lanes_proj = bike_lanes.to_crs(C.METRIC_CRS)
        try:
            joined = gpd.sjoin_nearest(
                stops_proj[["geometry"]],
                lanes_proj[["geometry"]],
                how="left",
                distance_col="bike_dist_m",
            )
            joined = joined[~joined.index.duplicated(keep="first")]
            stops_proj["bike_dist_m"] = joined["bike_dist_m"].fillna(np.inf)
        except Exception as exc:
            print(f"  [cand] bike-lane distance join failed ({exc}) — skipping filter")
            stops_proj["bike_dist_m"] = np.inf
    else:
        stops_proj["bike_dist_m"] = np.inf

    stop_candidates = stops_proj[
        ["stop_id", "stop_name", "is_rail", "bike_dist_m", "geometry"]
    ].copy()
    stop_candidates["candidate_type"] = "stop"

    extra_rows: list[dict] = []
    if lanes_proj is not None and not lanes_proj.empty:
        min_offset_m = 10.0
        max_offset_m = min(C.BIKE_PROXIMITY_M, 200.0)
        lanes_indexed = lanes_proj.reset_index(drop=True).copy()
        lanes_indexed["lane_idx"] = lanes_indexed.index

        near_lanes = gpd.sjoin_nearest(
            stop_candidates,
            lanes_indexed[["lane_idx", "geometry"]],
            how="left",
            distance_col="lane_dist_m",
            max_distance=max_offset_m,
        )
        near_lanes = near_lanes[~near_lanes.index.duplicated(keep="first")]

        for idx, row in near_lanes.iterrows():
            if row.get("bike_dist_m", np.inf) > C.BIKE_PROXIMITY_M:
                continue
            lane_dist = row.get("lane_dist_m", np.inf)
            if not np.isfinite(lane_dist) or lane_dist < min_offset_m:
                continue
            lane_idx = row.get("lane_idx")
            if pd.isna(lane_idx):
                continue
            stop_pt = stop_candidates.loc[idx, "geometry"]
            lane_geom = lanes_indexed.loc[int(lane_idx), "geometry"]
            try:
                _, lane_pt = nearest_points(stop_pt, lane_geom)
            except Exception:
                continue
            extra_rows.append({
                "stop_id":        f"LANE-{row['stop_id']}",
                "stop_name":      f"{row['stop_name']} (bike lane)",
                "is_rail":        row["is_rail"],
                "bike_dist_m":    float(lane_dist),
                "geometry":       lane_pt,
                "candidate_type": "bike_lane",
                "anchor_stop_id": row["stop_id"],
            })

    if extra_rows:
        lane_candidates = gpd.GeoDataFrame(extra_rows, crs=C.METRIC_CRS)
        result = gpd.GeoDataFrame(
            pd.concat([stop_candidates, lane_candidates], ignore_index=True),
            crs=C.METRIC_CRS,
        )
        print(f"  [cand] Added {len(lane_candidates):,} bike-lane offset candidates")
    else:
        result = stop_candidates

    result = _dedupe_columns(result)
    result["stop_type"] = result["is_rail"].map({True: "rail", False: "bus"})

    print(f"  [cand] {len(result):,} candidate stops "
          f"({result['is_rail'].sum()} rail, {(~result['is_rail']).sum()} bus)")
    print(f"  [cand] Stops with bike lane within 300 m: "
          f"{(result['bike_dist_m'] <= 300).sum()}")
    return result


# ---------------------------------------------------------------------------
# 4. Greedy max-coverage hub selection
# ---------------------------------------------------------------------------

def greedy_hub_selection(
    candidates: gpd.GeoDataFrame,
    pop_grid: np.ndarray,
    cover_radius_m: float = C.WALK_10MIN_M,
    target_coverage: float = C.TARGET_COVERAGE,
    max_hubs: int = C.MAX_HUBS,
) -> tuple[gpd.GeoDataFrame, dict]:
    """
    Greedy max-coverage facility location.

    At each iteration:
      - pick the candidate that covers the most newly-uncovered
        population-weighted grid points within cover_radius_m
      - Rail stations and stops close to bike lanes are tie-broken first

    Returns (selected_hubs_gdf, stats_dict).
    """
    pop_xy      = pop_grid[:, :2]
    pop_weights = pop_grid[:, 2]
    total_pop   = pop_weights.sum()

    print(f"  [greedy] Pre-computing coverage sets for {len(candidates):,} candidates …")
    grid_tree = _NNTree(pop_xy)
    cand_xy   = np.array([(g.x, g.y) for g in candidates.geometry])
    coverage_sets = []
    for xy in cand_xy:
        coverage_sets.append(grid_tree.query_ball_point(xy, cover_radius_m))

    # Compute a priority score (lower = higher priority in tie-breaking):
    # rail stations first, then stops nearest bike lanes
    bike_dists = candidates["bike_dist_m"].values
    is_rail    = candidates["is_rail"].values.astype(float)
    # Normalise bike distance to [0, 1]
    finite_mask = np.isfinite(bike_dists)
    if finite_mask.any():
        max_bd = bike_dists[finite_mask].max()
        norm_bike = np.where(finite_mask, bike_dists / max_bd, 1.0)
    else:
        norm_bike = np.ones(len(candidates))
    priority = norm_bike - is_rail * 2  # rail gets big bonus

    covered_mask = np.zeros(len(pop_xy), dtype=bool)
    selected_indices: list[int] = []
    remaining = set(range(len(candidates)))

    print(f"  [greedy] Starting selection (target {target_coverage:.0%} coverage) …")
    for step in range(max_hubs):
        if not remaining:
            break
        covered_pop = pop_weights[covered_mask].sum()
        if covered_pop / total_pop >= target_coverage:
            break

        # Find best candidate: most newly-covered pop, tie-broken by priority
        best_idx   = -1
        best_gain  = -1.0
        best_prio  = np.inf

        for i in remaining:
            newly = coverage_sets[i][~covered_mask[coverage_sets[i]]] \
                    if len(coverage_sets[i]) > 0 else np.array([], dtype=int)
            gain = pop_weights[newly].sum() if len(newly) > 0 else 0.0
            if gain > best_gain or (gain == best_gain and priority[i] < best_prio):
                best_gain  = gain
                best_idx   = i
                best_prio  = priority[i]

        if best_idx == -1:
            break

        # Update coverage
        idxs = coverage_sets[best_idx]
        covered_mask[idxs] = True
        selected_indices.append(best_idx)
        remaining.remove(best_idx)

        cov_pct = covered_mask.sum() / len(covered_mask) * 100
        pop_pct = pop_weights[covered_mask].sum() / total_pop * 100
        if (step + 1) % 10 == 0 or step < 5:
            print(f"    hub {step+1:3d}: +{best_gain:,.0f} pop covered "
                  f"→ {pop_pct:.1f}% total")

    final_pop_cov = pop_weights[covered_mask].sum() / total_pop
    stats = {
        "n_hubs":          len(selected_indices),
        "pop_coverage_pct": round(final_pop_cov * 100, 1),
        "total_pop":        round(total_pop),
    }
    print(f"  [greedy] Selected {len(selected_indices)} hubs, "
          f"population coverage: {final_pop_cov:.1%}")

    selected = candidates.iloc[selected_indices].copy()
    selected = selected.reset_index(drop=True)
    selected["hub_id"] = [f"HUB-{i+1:03d}" for i in range(len(selected))]
    selected["min_scooters"] = C.MIN_SCOOTERS_PER_HUB
    selected["walk_radius_m"] = cover_radius_m
    selected["pop_within_800m"] = [
        int(pop_weights[coverage_sets[i]].sum()) for i in selected_indices
    ]
    return selected, stats


# ---------------------------------------------------------------------------
# 5. Enrich hubs with context
# ---------------------------------------------------------------------------

def enrich_hubs(
    hubs: gpd.GeoDataFrame,
    stops: gpd.GeoDataFrame,
    tracts: Optional[gpd.GeoDataFrame],
    pop_grid: np.ndarray,
) -> gpd.GeoDataFrame:
    """Add population coverage, income context, and rationale to each hub."""
    hubs_proj  = hubs.to_crs(C.METRIC_CRS).copy()
    stops_proj = stops.to_crs(C.METRIC_CRS)

    # Nearest MARTA stop (for hubs that weren't placed directly on a stop)
    stop_xy = np.array([(g.x, g.y) for g in stops_proj.geometry])
    hub_xy  = np.array([(g.x, g.y) for g in hubs_proj.geometry])
    stop_tree = _NNTree(stop_xy)
    dists_to_stop, idx_stop = stop_tree.query(hub_xy)
    stop_name_col = None
    for c in ("stop_name", "name", "_name"):
        if c in stops_proj.columns:
            stop_name_col = c
            break
    if stop_name_col:
        hubs_proj["nearest_stop"] = stops_proj.iloc[idx_stop][stop_name_col].values
    hubs_proj["dist_to_stop_m"] = dists_to_stop.round(0).astype(int)

    # Population coverage — reuse greedy pre-compute when present; else radius
    if "pop_within_800m" not in hubs_proj.columns:
        print(f"  [enrich] Computing pop coverage for {len(hubs_proj)} hubs …")
        pop_xy = pop_grid[:, :2]
        pop_weights = pop_grid[:, 2]
        grid_tree = _NNTree(pop_xy)
        hubs_proj["pop_within_800m"] = [
            int(pop_weights[grid_tree.query_ball_point((g.x, g.y), C.WALK_10MIN_M)].sum())
            for g in hubs_proj.geometry
        ]
    else:
        print("  [enrich] Reusing pop_within_800m from hub selection")

    # Income context from tracts
    if tracts is not None:
        tracts_proj = tracts.to_crs(C.METRIC_CRS)
        income_col = None
        for c in ("median_hh_income", "income_quartile", "B19013_001E"):
            if c in tracts_proj.columns:
                income_col = c
                break
        if income_col:
            try:
                joined = gpd.sjoin_nearest(
                    hubs_proj[["hub_id", "geometry"]],
                    tracts_proj[[income_col, "geometry"]],
                    how="left", distance_col="_tdist"
                )
                # Build map from hub_id to income value
                inc_map = joined.drop_duplicates("hub_id").set_index("hub_id")[income_col]
                hubs_proj["median_income_tract"] = hubs_proj["hub_id"].map(inc_map)
            except Exception as e:
                print(f"  [enrich] income join skipped: {e}")

    # Rationale string
    def _rationale(row) -> str:
        parts = []
        if row.get("candidate_type") == "bike_lane":
            parts.append("bike-lane hub")
        elif row.get("is_rail"):
            parts.append("rail station hub")
        else:
            parts.append("bus stop hub")
        bd = row.get("bike_dist_m", np.inf)
        if np.isfinite(bd) and bd <= 100:
            parts.append("on bike lane")
        elif np.isfinite(bd) and bd <= 300:
            parts.append(f"{bd:.0f} m from bike lane")
        else:
            parts.append("no nearby bike lane")
        parts.append(f"covers ~{row.get('pop_within_800m', 0):,} residents")
        return "; ".join(parts)

    hubs_proj["rationale"] = hubs_proj.apply(_rationale, axis=1)

    return _dedupe_columns(hubs_proj.to_crs(C.WGS84))


# ---------------------------------------------------------------------------
# 6. Coverage comparison stats
# ---------------------------------------------------------------------------

def compute_coverage_stats(
    stops: gpd.GeoDataFrame,
    hubs: gpd.GeoDataFrame,
    pop_grid: np.ndarray,
) -> pd.DataFrame:
    """Compute before/after coverage statistics at multiple walk thresholds."""
    pop_xy      = pop_grid[:, :2]
    pop_weights = pop_grid[:, 2]
    total_pop   = pop_weights.sum()

    stops_proj = stops.to_crs(C.METRIC_CRS)
    hubs_proj  = hubs.to_crs(C.METRIC_CRS)

    stop_xy = np.array([(g.x, g.y) for g in stops_proj.geometry])
    hub_xy  = np.array([(g.x, g.y) for g in hubs_proj.geometry])
    # After hubs: nearest among all MARTA stops plus any new hub-only locations
    combined_xy = _unique_xy(np.vstack([stop_xy, hub_xy]))

    stop_tree     = _NNTree(stop_xy)
    combined_tree = _NNTree(combined_xy)

    rows = []
    for radius in [400, 800, 1200, 1600]:
        label_min = int(radius / C.WALK_SPEED_M_PER_MIN)

        # Before: nearest stop
        dists_before, _ = stop_tree.query(pop_xy)
        cov_before = pop_weights[dists_before <= radius].sum() / total_pop

        # After: nearest stop or hub
        dists_after, _ = combined_tree.query(pop_xy)
        cov_after = pop_weights[dists_after <= radius].sum() / total_pop

        rows.append({
            "walk_threshold_min": label_min,
            "radius_m":           radius,
            "coverage_before_pct": round(cov_before * 100, 1),
            "coverage_after_pct":  round(cov_after * 100, 1),
            "improvement_pp":      round((cov_after - cov_before) * 100, 1),
        })
    return pd.DataFrame(rows)


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main() -> None:
    print("=" * 60)
    print("Hub Placement Optimizer — Atlanta First/Last-Mile")
    print("=" * 60)

    # Ensure output directories exist
    for d in (C.OUTPUTS_DIR, C.MAPS_DIR, C.TABLES_DIR):
        d.mkdir(parents=True, exist_ok=True)

    # --- Load data ---
    print("\n[1] Loading MARTA stops …")
    if not C.MARTA_STOPS_FILE.exists():
        raise FileNotFoundError(
            f"MARTA stops not found: {C.MARTA_STOPS_FILE}\n"
            "Run value/scripts/01_fetch_marta_gtfs.py first."
        )
    stops = gpd.read_file(C.MARTA_STOPS_FILE)
    print(f"  Loaded {len(stops):,} MARTA stops")

    print("\n[2] Loading census tracts …")
    tracts = None
    for f in (C.TRACT_GAPS_FILE, C.ATLANTA_TRACTS_FILE):
        if f.exists():
            tracts = gpd.read_file(f)
            print(f"  Loaded {len(tracts):,} tracts from {f.name}")
            break
    if tracts is None:
        print("  WARNING: No tract data found — coverage weights will be uniform")

    print("\n[3] Loading / fetching bike lane data …")
    bike_lanes = load_bike_lanes()

    print("\n[4] Building population grid …")
    if tracts is not None:
        pop_grid = build_population_grid(tracts)
    else:
        # Fallback: uniform grid using a dummy GeoDataFrame projected over Atlanta
        dummy = gpd.GeoDataFrame(
            {"_pop_float": [1.0]},
            geometry=gpd.points_from_xy([-84.388], [33.749]),
            crs=C.WGS84,
        ).to_crs(C.METRIC_CRS)
        cx, cy = dummy.geometry.iloc[0].x, dummy.geometry.iloc[0].y
        # Atlanta spans roughly 25×25 km
        xs = np.arange(cx - 13000, cx + 13000, C.GRID_SPACING_M)
        ys = np.arange(cy - 13000, cy + 13000, C.GRID_SPACING_M)
        XX, YY = np.meshgrid(xs, ys)
        pop_grid = np.column_stack([XX.ravel(), YY.ravel(), np.ones(XX.size)])
        print(f"  Uniform grid: {len(pop_grid):,} points")

    print("\n[5] Building candidate hub locations …")
    candidates = build_candidates(stops, bike_lanes, tracts)

    print("\n[6] Running greedy max-coverage selection …")
    selected_hubs, stats = greedy_hub_selection(candidates, pop_grid)

    print("\n[7] Enriching hub metadata …")
    hubs = enrich_hubs(selected_hubs, stops, tracts, pop_grid)

    print("\n[8] Computing coverage comparison …")
    coverage_df = compute_coverage_stats(stops, hubs, pop_grid)
    print("\nCoverage comparison:")
    print(coverage_df.to_string(index=False))

    print("\n[9] Saving outputs …")
    # Hub GeoJSON
    hubs.to_file(str(C.HUB_SITES_FILE), driver="GeoJSON")
    print(f"  → {C.HUB_SITES_FILE}")

    # Hub summary CSV
    summary_cols = [c for c in [
        "hub_id", "stop_name", "stop_type", "candidate_type", "is_rail",
        "bike_dist_m", "dist_to_stop_m", "pop_within_800m",
        "walk_radius_m", "min_scooters", "rationale",
    ] if c in hubs.columns]
    hubs[summary_cols].to_csv(C.HUB_SUMMARY_FILE, index=False)
    print(f"  → {C.HUB_SUMMARY_FILE}")

    # Coverage comparison CSV
    coverage_df.to_csv(C.COVERAGE_FILE, index=False)
    print(f"  → {C.COVERAGE_FILE}")

    print(f"\n{'=' * 60}")
    print(f"RESULT: {stats['n_hubs']} hubs selected")
    print(f"Population coverage: {stats['pop_coverage_pct']:.1f}% within "
          f"{C.WALK_10MIN_M} m ({C.WALK_10MIN_M / C.WALK_SPEED_M_PER_MIN:.0f}-min walk)")
    print(
        f"10-min walk coverage: "
        f"{coverage_df.loc[coverage_df['radius_m']==800, 'coverage_before_pct'].values[0]:.1f}% "
        f"→ "
        f"{coverage_df.loc[coverage_df['radius_m']==800, 'coverage_after_pct'].values[0]:.1f}%"
    )
    print("=" * 60)


if __name__ == "__main__":
    main()
