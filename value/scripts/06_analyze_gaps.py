"""06 - Merge all layers and compute the first/last-mile gap metrics.

Joins tracts (income), MARTA stops, scooter snapshots, bike lanes, jobs, and the
Reach/equity zones into one tract-level table, then summarizes by income
quartile to test the diagnostic hypotheses. Also drives map generation (07).

Per-tract metrics computed:
    dist_rail_m              distance from tract centroid to nearest MARTA rail stop
    dist_bus_m               distance from tract centroid to nearest bus stop
    scooters_400m            available scooters within 400m of centroid (latest snapshot)
    scooters_per_km2         scooter density over tract area
    dist_nearest_scooter_m   distance from centroid to the single nearest parked scooter
    pct_pop_within_400m      share of tract population within 400m of any parked scooter
    jobs_total               LODES jobs located in tract
    jobs_low_wage            LODES jobs paying <= $1,250/month
    in_reach_zone            centroid falls inside any MARTA Reach zone
    in_equity_zone           centroid falls inside any ATLDOT equity zone
    protected_lane_400m      any protected bike lane within 400m of centroid

Outputs:
    data/processed/tract_gap_metrics.geojson
    outputs/tables/gap_summary_by_income.csv
    outputs/tables/scooter_accessibility_by_income.csv   <- NEW
    outputs/tables/headline_metrics.csv

Run: python 06_analyze_gaps.py    (then optionally: python 07_make_maps.py)
"""

from __future__ import annotations

import geopandas as gpd
import pandas as pd

import config as C


def _load(name: str) -> gpd.GeoDataFrame | None:
    path = C.PROCESSED_DIR / name
    if not path.exists():
        print(f"[06] WARNING: missing {path} - related metrics will be skipped.")
        return None
    return gpd.read_file(path)


def nearest_distance(points_m: gpd.GeoSeries, targets_m: gpd.GeoDataFrame) -> pd.Series:
    """Vectorized nearest-neighbor distance (meters) using a unary union."""
    if targets_m is None or targets_m.empty:
        return pd.Series(pd.NA, index=points_m.index)
    union = targets_m.geometry.union_all() if hasattr(targets_m.geometry, "union_all") \
        else targets_m.geometry.unary_union
    return points_m.distance(union)


def main() -> None:
    tracts = _load("atlanta_tracts.geojson")
    if tracts is None:
        raise SystemExit("[06] Run 02_fetch_census_acs.py first (need tracts).")

    stops = _load("marta_stops.geojson")
    scooters = _load("scooters_latest.geojson")
    bike = _load("bike_lanes.geojson")
    reach = _load("marta_reach_zones.geojson")
    equity = _load("atldot_equity_zones.geojson")

    # Project everything to meters for distance/area math.
    tracts_m = tracts.to_crs(C.METRIC_CRS)
    centroids_m = tracts_m.geometry.centroid

    # --- Distance to transit -------------------------------------------------
    if stops is not None:
        stops_m = stops.to_crs(C.METRIC_CRS)
        rail_m = stops_m[stops_m["mode"] == "rail"]
        bus_m = stops_m[stops_m["mode"] == "bus"]
        tracts["dist_rail_m"] = nearest_distance(centroids_m, rail_m).round(0).values
        tracts["dist_bus_m"] = nearest_distance(centroids_m, bus_m).round(0).values

    # --- Scooter availability & accessibility --------------------------------
    if scooters is not None and not scooters.empty:
        scoot_m = scooters.to_crs(C.METRIC_CRS)
        buffers = centroids_m.buffer(C.SCOOTER_NEARBY_M)
        scoot_sindex = scoot_m.sindex
        counts = []
        for buf in buffers:
            idx = list(scoot_sindex.intersection(buf.bounds))
            if not idx:
                counts.append(0)
                continue
            cand = scoot_m.iloc[idx]
            counts.append(int(cand.intersects(buf).sum()))
        tracts["scooters_400m"] = counts
        tracts["scooters_per_km2"] = (
            tracts["scooters_400m"] / (3.14159 * (C.SCOOTER_NEARBY_M / 1000) ** 2)
        ).round(2)

        # Distance from each tract centroid to its single nearest parked scooter.
        # This is the core physical-accessibility metric: a resident in a tract
        # whose nearest scooter is 800m away faces a meaningfully higher barrier
        # than one whose nearest scooter is 100m away.
        tracts["dist_nearest_scooter_m"] = nearest_distance(
            centroids_m, scoot_m
        ).round(0).values

        # Share of tract population within 400m of any parked scooter.
        # Uses tract centroid as a proxy for population location; tracts with
        # 0 scooters within 400m get 0%.
        if "population_total" in tracts.columns:
            tracts["pct_pop_within_400m"] = (
                (tracts["scooters_400m"] > 0).astype(float) * 100
            ).round(1)

        # Share of parked scooters that sit within 400m of a MARTA stop —
        # i.e., are they placed where they are actually useful for first/last mile?
        if stops is not None:
            stops_m_all = stops.to_crs(C.METRIC_CRS)
            stop_union = (
                stops_m_all.geometry.union_all()
                if hasattr(stops_m_all.geometry, "union_all")
                else stops_m_all.geometry.unary_union
            )
            scoot_near_transit = (
                scoot_m.geometry.distance(stop_union) <= C.SCOOTER_NEARBY_M
            )
            n_near = int(scoot_near_transit.sum())
            pct_near = round(100 * n_near / len(scoot_m), 1)
            print(
                f"[06] Scooter-transit accessibility: "
                f"{n_near}/{len(scoot_m)} parked scooters ({pct_near}%) "
                f"are within {C.SCOOTER_NEARBY_M}m of a MARTA stop."
            )

    # --- Protected bike lane proximity --------------------------------------
    if bike is not None and not bike.empty:
        prot_m = bike[bike["protected"] == True].to_crs(C.METRIC_CRS)  # noqa: E712
        if not prot_m.empty:
            union = prot_m.geometry.union_all() if hasattr(prot_m.geometry, "union_all") \
                else prot_m.geometry.unary_union
            tracts["protected_lane_400m"] = (
                centroids_m.distance(union) <= C.SCOOTER_NEARBY_M
            ).values

    # --- Zone membership -----------------------------------------------------
    centroids_wgs = gpd.GeoDataFrame(
        geometry=tracts_m.geometry.centroid, crs=C.METRIC_CRS
    ).to_crs(C.WGS84)
    if reach is not None:
        joined = gpd.sjoin(centroids_wgs, reach[["geometry"]], how="left", predicate="within")
        tracts["in_reach_zone"] = joined.index_right.notna().groupby(level=0).any().values
    if equity is not None:
        joined = gpd.sjoin(centroids_wgs, equity[["geometry"]], how="left", predicate="within")
        tracts["in_equity_zone"] = joined.index_right.notna().groupby(level=0).any().values

    # --- Jobs ----------------------------------------------------------------
    jobs_path = C.PROCESSED_DIR / "jobs_by_tract.csv"
    if jobs_path.exists():
        jobs = pd.read_csv(jobs_path, dtype={"GEOID": str})
        tracts = tracts.merge(jobs, on="GEOID", how="left")

    # --- Persist tract-level layer ------------------------------------------
    out = C.PROCESSED_DIR / "tract_gap_metrics.geojson"
    tracts.to_file(out, driver="GeoJSON")
    print(f"[06] Wrote tract gap metrics -> {out}")

    # --- Summaries by income quartile ---------------------------------------
    agg = {}
    for col in [
        "dist_rail_m",
        "dist_bus_m",
        "scooters_400m",
        "scooters_per_km2",
        "dist_nearest_scooter_m",
        "pct_no_vehicle",
        "pct_below_poverty",
        "jobs_total",
        "jobs_low_wage",
    ]:
        if col in tracts:
            agg[col] = "median"
    summary = tracts.groupby("income_quartile", observed=True).agg(agg)

    if "protected_lane_400m" in tracts:
        summary["pct_tracts_with_protected_lane"] = (
            tracts.groupby("income_quartile", observed=True)["protected_lane_400m"]
            .mean()
            .mul(100)
            .round(1)
        )
    if "scooters_400m" in tracts:
        summary["pct_tracts_zero_scooters"] = (
            tracts.assign(zero=tracts["scooters_400m"] == 0)
            .groupby("income_quartile", observed=True)["zero"]
            .mean()
            .mul(100)
            .round(1)
        )
    if "pct_pop_within_400m" in tracts:
        summary["pct_tracts_scooter_reachable"] = (
            tracts.groupby("income_quartile", observed=True)["pct_pop_within_400m"]
            .mean()
            .round(1)
        )
    summary.to_csv(C.TABLES_DIR / "gap_summary_by_income.csv")
    print(f"[06] Wrote {C.TABLES_DIR / 'gap_summary_by_income.csv'}")
    print(summary.to_string())

    # --- Scooter accessibility table (focused output for the brief) ---------
    access_cols = [
        c for c in [
            "dist_nearest_scooter_m",
            "scooters_400m",
            "pct_pop_within_400m",
            "pct_tracts_zero_scooters",
            "pct_tracts_scooter_reachable",
            "dist_rail_m",
            "pct_no_vehicle",
            "pct_below_poverty",
        ] if c in summary.columns or c in tracts.columns
    ]
    if access_cols:
        # Pull per-tract columns that weren't aggregated into summary yet
        extra = {}
        for col in ["pct_pop_within_400m"]:
            if col in tracts.columns and col not in summary.columns:
                extra[col] = tracts.groupby("income_quartile", observed=True)[col].mean().round(1)
        access_summary = summary[[c for c in access_cols if c in summary.columns]].copy()
        for col, vals in extra.items():
            access_summary[col] = vals
        access_summary.to_csv(C.TABLES_DIR / "scooter_accessibility_by_income.csv")
        print(f"\n[06] Scooter accessibility by income quartile:")
        print(access_summary.to_string())

    # --- Headline metrics for the brief -------------------------------------
    headline = {}
    low = tracts[tracts["income_quartile"] == "Q1_low"]
    high = tracts[tracts["income_quartile"] == "Q4_high"]
    if "scooters_per_km2" in tracts:
        headline["scooter_density_low_income"] = round(low["scooters_per_km2"].median(), 2)
        headline["scooter_density_high_income"] = round(high["scooters_per_km2"].median(), 2)
    if "dist_nearest_scooter_m" in tracts:
        headline["median_dist_nearest_scooter_low_income_m"] = round(
            low["dist_nearest_scooter_m"].median(), 0
        )
        headline["median_dist_nearest_scooter_high_income_m"] = round(
            high["dist_nearest_scooter_m"].median(), 0
        )
    if "pct_pop_within_400m" in tracts:
        headline["pct_tracts_scooter_reachable_low_income"] = round(
            low["pct_pop_within_400m"].mean(), 1
        )
        headline["pct_tracts_scooter_reachable_high_income"] = round(
            high["pct_pop_within_400m"].mean(), 1
        )
    if "dist_rail_m" in tracts:
        headline["median_dist_rail_low_income_m"] = round(low["dist_rail_m"].median(), 0)
        headline["median_dist_rail_high_income_m"] = round(high["dist_rail_m"].median(), 0)
    if "in_reach_zone" in tracts:
        lowpop = low["population_total"].sum()
        lowpop_in_reach = low.loc[low["in_reach_zone"] == True, "population_total"].sum()  # noqa: E712
        headline["pct_low_income_pop_in_reach_zone"] = round(
            100 * lowpop_in_reach / lowpop, 1
        ) if lowpop else None
    pd.Series(headline, name="value").to_csv(C.TABLES_DIR / "headline_metrics.csv")
    print(f"[06] Wrote {C.TABLES_DIR / 'headline_metrics.csv'}")
    print(pd.Series(headline).to_string())


if __name__ == "__main__":
    main()
