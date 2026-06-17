"""10 - Quantify the three-stakeholder impact of improper scooter parking.

Combines the GBFS scooter snapshot(s), the parking-context geometry (script 08),
and the complaints layer (script 09) to produce:

  1. parking_proxy_metrics.csv  - how many parked scooters trip each proxy-
     violation rule, overall and by tract income quartile (equity lens).
  2. stakeholder_cost_model.csv - low/med/high scenario cost/exposure for each
     stakeholder (company, riders+pedestrians, government), driven by the
     transparent COST_MODEL parameters in config.py.
  3. complaints_summary.csv     - complaint volume, status mix, and response-time
     gap vs the 2-hour rule (when SeeClickFix exposes timestamps).

Proxy flags (approximations; GBFS cannot measure the 5-ft rule directly):
    in_park, on_building, on_beltline, blocks_transit, cluster_pileup,
    idle_abandoned (only if >=2 snapshots exist).

Run after 03 (+ ideally 08, 09, 06):
    python 10_analyze_parking_impact.py
"""

from __future__ import annotations

import glob

import geopandas as gpd
import pandas as pd

import config as C


def _load(name: str):
    path = C.PROCESSED_DIR / name
    if not path.exists():
        print(f"[10] note: {name} not found - related flags skipped.")
        return None
    gdf = gpd.read_file(path)
    return gdf if not gdf.empty else None


def _within_distance(points_m, target_m, dist) -> pd.Series:
    """Boolean Series: is each point within `dist` meters of any target geom?"""
    if target_m is None or target_m.empty:
        return pd.Series(False, index=points_m.index)
    union = (
        target_m.geometry.union_all()
        if hasattr(target_m.geometry, "union_all")
        else target_m.geometry.unary_union
    )
    return points_m.distance(union) <= dist


def compute_proxy_flags(scoot: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
    scoot_m = scoot.to_crs(C.METRIC_CRS)
    pts = scoot_m.geometry

    parks = _load("parking_context_parks.geojson")
    buildings = _load("parking_context_buildings.geojson")
    trails = _load("parking_context_trails.geojson")
    transit = _load("parking_context_transit.geojson")

    parks_m = parks.to_crs(C.METRIC_CRS) if parks is not None else None
    buildings_m = buildings.to_crs(C.METRIC_CRS) if buildings is not None else None
    trails_m = trails.to_crs(C.METRIC_CRS) if trails is not None else None
    transit_m = transit.to_crs(C.METRIC_CRS) if transit is not None else None

    scoot["in_park"] = _within_distance(pts, parks_m, C.PARK_BUFFER_M).values
    scoot["on_building"] = _within_distance(pts, buildings_m, C.BUILDING_BUFFER_M).values
    scoot["on_beltline"] = _within_distance(pts, trails_m, C.BELTLINE_BUFFER_M).values
    scoot["blocks_transit"] = _within_distance(pts, transit_m, C.TRANSIT_BLOCK_M).values

    # Cluster pile-ups: count neighbors within PILEUP_RADIUS_M.
    sindex = scoot_m.sindex
    pileup = []
    for geom in pts:
        idx = list(sindex.intersection(geom.buffer(C.PILEUP_RADIUS_M).bounds))
        cand = scoot_m.iloc[idx]
        n = int((cand.distance(geom) <= C.PILEUP_RADIUS_M).sum())  # includes self
        pileup.append(n >= C.PILEUP_MIN_COUNT)
    scoot["cluster_pileup"] = pileup

    # `on_building` is intentionally EXCLUDED from any_violation: Atlanta rules
    # permit parking against a building when >=5 ft of clearance remains, so a
    # footprint hit (often GPS noise next to a wall) is a weak, misleading
    # signal. It is retained as an informational column only.
    scoot["any_violation"] = scoot[
        ["in_park", "on_beltline", "blocks_transit", "cluster_pileup"]
    ].any(axis=1)
    return scoot


def detect_idle(scoot: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
    """Flag devices that sit in ~the same spot across >=2 snapshots."""
    snaps = sorted(glob.glob(str(C.PROCESSED_DIR / "scooters_2*.geojson")))
    if len(snaps) < 2:
        scoot["idle_abandoned"] = pd.NA
        print("[10] idle/abandoned needs >=2 snapshots; skipped (run 03 again later).")
        return scoot
    prev = gpd.read_file(snaps[-2]).to_crs(C.METRIC_CRS)
    cur_m = scoot.to_crs(C.METRIC_CRS)
    union = (
        prev.geometry.union_all()
        if hasattr(prev.geometry, "union_all")
        else prev.geometry.unary_union
    )
    scoot["idle_abandoned"] = (
        cur_m.geometry.distance(union) <= C.IDLE_MOVE_TOLERANCE_M
    ).values
    return scoot


def proxy_metrics_table(scoot: gpd.GeoDataFrame) -> pd.DataFrame:
    flags = [
        "in_park", "on_building", "on_beltline", "blocks_transit",
        "cluster_pileup", "any_violation",
    ]
    n = len(scoot)
    rows = []
    for f in flags:
        c = int(scoot[f].sum())
        rows.append({"flag": f, "count": c, "pct_of_fleet": round(100 * c / n, 1)})
    if "idle_abandoned" in scoot and scoot["idle_abandoned"].notna().any():
        c = int(scoot["idle_abandoned"].sum())
        rows.append(
            {"flag": "idle_abandoned", "count": c, "pct_of_fleet": round(100 * c / n, 1)}
        )
    return pd.DataFrame(rows)


def equity_breakdown(scoot: gpd.GeoDataFrame) -> pd.DataFrame | None:
    tracts = _load("tract_gap_metrics.geojson")
    if tracts is None or "income_quartile" not in tracts:
        return None
    joined = gpd.sjoin(
        scoot.to_crs(C.WGS84),
        tracts[["income_quartile", "geometry"]].to_crs(C.WGS84),
        how="left",
        predicate="within",
    )
    grp = joined.groupby("income_quartile", observed=True).agg(
        scooters=("any_violation", "size"),
        violations=("any_violation", "sum"),
        blocks_transit=("blocks_transit", "sum"),
    )
    grp["pct_violating"] = (100 * grp["violations"] / grp["scooters"]).round(1)
    return grp.reset_index()


def cost_model(scoot: gpd.GeoDataFrame, complaints: gpd.GeoDataFrame | None) -> pd.DataFrame:
    cm = C.COST_MODEL
    fleet = len(scoot)
    observed_viol_rate = float(scoot["any_violation"].mean()) if fleet else 0.0
    n_complaints = 0 if complaints is None else len(complaints)

    rows = []
    for level in ("low", "med", "high"):
        # Use the larger of observed proxy rate and literature rate as a blended
        # violation rate so the model is grounded in both data and benchmarks.
        lit_rate = cm["noncompliance_rate"][level]
        viol_rate = max(observed_viol_rate, lit_rate) if level == "high" else lit_rate
        violations = fleet * viol_rate
        severe = violations * cm["severe_violation_share"]
        enforced = violations * cm["enforced_fraction"][level]

        company = (
            enforced * cm["fine_per_offense_usd"]
            + violations * cm["reposition_cost_usd"][level]
            + enforced * cm["impound_cost_usd"][level]  # operator pays impound
        )
        government = (
            max(n_complaints, enforced) * cm["city_per_complaint_usd"][level]
            + enforced * cm["impound_cost_usd"][level]
        )
        rows.append(
            {
                "scenario": level,
                "fleet_observed": fleet,
                "violation_rate": round(viol_rate, 3),
                "est_violating_devices": round(violations),
                "est_severe_ada_blocking": round(severe),
                "company_cost_usd_per_snapshot": round(company),
                "government_cost_usd_per_snapshot": round(government),
                "people_devices_blocking_transit": int(scoot["blocks_transit"].sum()),
            }
        )
    return pd.DataFrame(rows)


def complaints_summary(complaints: gpd.GeoDataFrame | None) -> pd.DataFrame:
    if complaints is None or complaints.empty:
        return pd.DataFrame(
            [{"metric": "scooter_complaints_found", "value": 0,
              "note": "SeeClickFix returned none; use ATLDOT annual-report fallback"}]
        )
    rows = [{"metric": "scooter_complaints_found", "value": len(complaints), "note": ""}]
    if "status" in complaints:
        for status, c in complaints["status"].value_counts().items():
            rows.append({"metric": f"status_{status}", "value": int(c), "note": ""})
    # Response-time gap vs the 2-hour rule, if timestamps exist.
    if {"created_at", "acknowledged_at"}.issubset(complaints.columns):
        ts = complaints.dropna(subset=["created_at", "acknowledged_at"]).copy()
        if not ts.empty:
            created = pd.to_datetime(ts["created_at"], errors="coerce", utc=True)
            ack = pd.to_datetime(ts["acknowledged_at"], errors="coerce", utc=True)
            hours = (ack - created).dt.total_seconds() / 3600
            hours = hours.dropna()
            if not hours.empty:
                rows.append({"metric": "median_ack_hours", "value": round(float(hours.median()), 2), "note": "2hr rule"})
                rows.append({"metric": "pct_over_2hr", "value": round(100 * float((hours > 2).mean()), 1), "note": ""})
    return pd.DataFrame(rows)


def main() -> None:
    scoot = _load("scooters_latest.geojson")
    if scoot is None:
        raise SystemExit("[10] Run 03_fetch_scooter_gbfs.py first (need scooters).")

    scoot = compute_proxy_flags(scoot)
    scoot = detect_idle(scoot)
    scoot.to_file(C.PROCESSED_DIR / "scooters_parking_flags.geojson", driver="GeoJSON")

    proxy = proxy_metrics_table(scoot)
    proxy.to_csv(C.TABLES_DIR / "parking_proxy_metrics.csv", index=False)
    print("[10] parking_proxy_metrics.csv\n" + proxy.to_string(index=False))

    equity = equity_breakdown(scoot)
    if equity is not None:
        equity.to_csv(C.TABLES_DIR / "parking_proxy_by_income.csv", index=False)
        print("[10] parking_proxy_by_income.csv\n" + equity.to_string(index=False))

    complaints = _load("scooter_complaints.geojson")
    csum = complaints_summary(complaints)
    csum.to_csv(C.TABLES_DIR / "complaints_summary.csv", index=False)
    print("[10] complaints_summary.csv\n" + csum.to_string(index=False))

    costs = cost_model(scoot, complaints)
    costs.to_csv(C.TABLES_DIR / "stakeholder_cost_model.csv", index=False)
    print("[10] stakeholder_cost_model.csv\n" + costs.to_string(index=False))
    print(
        "[10] NOTE: cost figures are transparent SCENARIO ranges from "
        "config.COST_MODEL, not official totals. See brief/02_parking_impact.md."
    )


if __name__ == "__main__":
    main()
