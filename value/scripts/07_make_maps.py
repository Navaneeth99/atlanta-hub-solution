"""07 - Render diagnostic maps from tract_gap_metrics.geojson.

Maps produced:
    1. income_vs_rail_distance.png     - median income choropleth + rail stops
    2. population_density.png          - population density choropleth (people/km²)
    3. scooter_transit_heatmap.png     - scooter parking heatmap (hexbin) +
                                         MARTA rail routes + stops +
                                         below-25th-pct income population mask
    4. reach_zones_vs_low_income.png   - low-income tracts + Reach + equity zones
    5. scooter_availability_status.png - scooter status map: active / stale /
                                         abandoned / low-battery / disabled

Run after 06_analyze_gaps.py:
    python 07_make_maps.py
Requires 01_fetch_marta_gtfs.py for route lines (map 3).
Requires 03_fetch_scooter_gbfs.py to have been re-run after this update
for the disabled layer and last_reported field (map 5).
"""

from __future__ import annotations

import numpy as np
import pandas as pd
import geopandas as gpd
import matplotlib.pyplot as plt
import matplotlib.colors as mcolors
from matplotlib.lines import Line2D
from matplotlib.patches import Patch

import config as C


def _load(name: str):
    path = C.PROCESSED_DIR / name
    return gpd.read_file(path) if path.exists() else None


# ---------------------------------------------------------------------------
# Map 1 — Income choropleth + rail stops  (unchanged)
# ---------------------------------------------------------------------------
def map_income_vs_rail(tracts, stops):
    fig, ax = plt.subplots(figsize=(9, 9))
    tracts.plot(
        column="median_hh_income",
        cmap="viridis",
        scheme="quantiles",
        k=5,
        legend=True,
        legend_kwds={"title": "Median HH income ($)", "loc": "upper left"},
        ax=ax,
        edgecolor="white",
        linewidth=0.15,
        missing_kwds={"color": "lightgrey", "label": "No data"},
    )
    income_legend = ax.get_legend()

    if stops is not None:
        rail = stops[stops["mode"] == "rail"]
        rail.plot(ax=ax, color="red", markersize=18)
        rail_handle = Line2D(
            [0], [0], marker="o", color="none", markerfacecolor="red",
            markersize=8, label="MARTA rail station",
        )
        ax.legend(handles=[rail_handle], loc="upper left",
                  bbox_to_anchor=(0.0, 0.80))
    if income_legend is not None:
        ax.add_artist(income_legend)

    ax.set_title("Median household income vs MARTA rail access — City of Atlanta")
    ax.axis("off")
    fig.tight_layout()
    fig.savefig(C.MAPS_DIR / "income_vs_rail_distance.png", dpi=300)
    plt.close(fig)
    print("[07] income_vs_rail_distance.png")


# ---------------------------------------------------------------------------
# Map 2 — Population density choropleth (NEW)
# ---------------------------------------------------------------------------
def map_population_density(tracts):
    if "population_total" not in tracts.columns:
        print("[07] skip population density map (no population_total column)")
        return

    tracts_m = tracts.to_crs(C.METRIC_CRS)
    tracts = tracts.copy()
    tracts["area_km2"] = tracts_m.geometry.area / 1e6
    tracts["pop_density_km2"] = (
        tracts["population_total"] / tracts["area_km2"]
    ).replace([np.inf, -np.inf], np.nan)

    fig, ax = plt.subplots(figsize=(9, 9))
    tracts.plot(
        column="pop_density_km2",
        cmap="YlOrRd",
        scheme="quantiles",
        k=5,
        legend=True,
        legend_kwds={"title": "Population / km²", "loc": "upper left"},
        ax=ax,
        edgecolor="white",
        linewidth=0.15,
        missing_kwds={"color": "lightgrey", "label": "No data"},
    )
    ax.set_title("Population density — City of Atlanta (census tracts)")
    ax.axis("off")
    fig.tight_layout()
    fig.savefig(C.MAPS_DIR / "population_density.png", dpi=300)
    plt.close(fig)
    print("[07] population_density.png")


# ---------------------------------------------------------------------------
# Map 3 — Scooter parking heatmap + MARTA routes + stops (NEW)
# ---------------------------------------------------------------------------
def map_scooter_transit_heatmap(tracts, scooters, rail_routes, bus_routes, stops):
    """Hexbin scooter heatmap + MARTA network + below-median-income pop-density mask.

    Layer order (bottom → top):
      1. All-tract outlines (neutral base)
      2. Rail route lines (dark red, bold)
      3. Scooter hexbin heatmap (YlOrRd)
      4. Below-median-income population density mask (Blues choropleth,
         semi-transparent) — highlights WHERE densely populated low-income
         areas sit relative to the scooter coverage
      5. Rail stations
    """
    if scooters is None or scooters.empty:
        print("[07] skip scooter heatmap (no scooter snapshot)")
        return

    # Mask: bottom income quartile only (< 25th percentile).
    below_median = tracts[
        tracts["income_quartile"] == "Q1_low"
    ].copy()

    # Compute population density for the mask tracts.
    if "population_total" in below_median.columns:
        tracts_m = below_median.to_crs(C.METRIC_CRS)
        below_median["area_km2"] = tracts_m.geometry.area / 1e6
        below_median["pop_density_km2"] = (
            below_median["population_total"] / below_median["area_km2"]
        ).replace([np.inf, -np.inf], np.nan)
        has_density = True
    else:
        has_density = False

    fig, ax = plt.subplots(figsize=(11, 11))

    # 1. All tract outlines — very thin neutral base
    tracts.plot(ax=ax, color="#f5f5f5", edgecolor="#dddddd", linewidth=0.1, zorder=1)

    # 2. Rail routes — dark-red
    if rail_routes is not None and not rail_routes.empty:
        rail_routes.plot(ax=ax, color="#8b0000", linewidth=1.8, alpha=0.95, zorder=2)

    # 3. Below-median-income population density mask — BELOW scooter heatmap
    if not below_median.empty:
        if has_density and below_median["pop_density_km2"].notna().any():
            # Fill with Blues choropleth, NO internal tract borders
            below_median.plot(
                column="pop_density_km2",
                cmap="Blues",
                scheme="quantiles",
                k=4,
                legend=False,
                ax=ax,
                alpha=0.50,
                edgecolor="none",       # no internal borders between tracts
                linewidth=0.0,
                zorder=3,
                missing_kwds={"color": "none"},
            )
            # Draw only the outer perimeter of the dissolved mask region
            outer = gpd.GeoDataFrame(
                geometry=[below_median.union_all()
                           if hasattr(below_median, "union_all")
                           else below_median.geometry.unary_union],
                crs=below_median.crs,
            )
            outer.boundary.plot(ax=ax, color="#1a6eb5", linewidth=0.8, zorder=3)

            sm = plt.cm.ScalarMappable(
                cmap="Blues",
                norm=mcolors.Normalize(
                    vmin=below_median["pop_density_km2"].quantile(0.05),
                    vmax=below_median["pop_density_km2"].quantile(0.95),
                ),
            )
            sm.set_array([])
            cb2 = fig.colorbar(sm, ax=ax, shrink=0.30, pad=0.06, aspect=20,
                               location="right")
            cb2.set_label("Pop. density / km²\n(bottom income quartile, <25th pct)", fontsize=8)
        else:
            below_median_dissolved = gpd.GeoDataFrame(
                geometry=[below_median.union_all()
                           if hasattr(below_median, "union_all")
                           else below_median.geometry.unary_union],
                crs=below_median.crs,
            )
            below_median_dissolved.plot(
                ax=ax, color="#1a6eb5", alpha=0.30, edgecolor="none",
                linewidth=0.0, zorder=3,
            )
            below_median_dissolved.boundary.plot(
                ax=ax, color="#1a6eb5", linewidth=0.8, zorder=3,
            )

    # 4. Scooter hexbin heatmap — IN FRONT of the population mask
    xs = scooters.geometry.x.values
    ys = scooters.geometry.y.values
    hb = ax.hexbin(
        xs, ys,
        gridsize=60,
        cmap="YlOrRd",
        mincnt=1,
        alpha=0.80,
        linewidths=0.0,
        zorder=4,
    )
    cb = fig.colorbar(hb, ax=ax, shrink=0.30, pad=0.01, aspect=20,
                      location="right")
    cb.set_label("Parked scooters / hex cell", fontsize=8)

    # 5. Rail stations on top
    if stops is not None:
        rail_stops = stops[stops["mode"] == "rail"]
        if not rail_stops.empty:
            rail_stops.plot(ax=ax, color="#8b0000", markersize=22,
                            edgecolor="white", linewidth=0.5, zorder=5)

    # Legend
    handles = []
    if rail_routes is not None and not rail_routes.empty:
        handles.append(Line2D([0], [0], color="#8b0000", linewidth=2.5,
                              label="Rail route"))
    if stops is not None and not stops[stops["mode"] == "rail"].empty:
        handles.append(Line2D([0], [0], marker="o", color="none",
                              markerfacecolor="#8b0000", markeredgecolor="white",
                              markersize=9, label="Rail station"))
    handles.append(Patch(facecolor="#d73027", alpha=0.80,
                         label=f"Scooter density (n={len(scooters):,})"))
    handles.append(Patch(facecolor="#1a6eb5", alpha=0.45,
                         edgecolor="#1a6eb5",
                         label="Pop. density — bottom income quartile (<25th pct)"))
    ax.legend(handles=handles, loc="upper left", fontsize=8)

    ax.set_title(
        "Parked scooter density, MARTA rail network & lowest-income population\n"
        "(bottom income quartile, <25th pct) — City of Atlanta",
        fontsize=11, pad=10,
    )
    ax.axis("off")
    fig.tight_layout()
    fig.savefig(C.MAPS_DIR / "scooter_transit_heatmap.png", dpi=300)
    plt.close(fig)
    print("[07] scooter_transit_heatmap.png")


# ---------------------------------------------------------------------------
# Map 4 — Reach zones vs low-income tracts  (unchanged)
# ---------------------------------------------------------------------------
def map_reach_vs_low_income(tracts, reach, equity):
    fig, ax = plt.subplots(figsize=(9, 9))
    low = tracts[tracts["income_quartile"] == "Q1_low"]
    tracts.plot(ax=ax, color="white", edgecolor="lightgrey", linewidth=0.15)
    low.plot(ax=ax, color="#c44", alpha=0.6, edgecolor="none", linewidth=0.0)
    handles = [Patch(facecolor="#c44", alpha=0.6, label="Lowest-income quartile tracts")]
    if reach is not None:
        reach.boundary.plot(ax=ax, color="navy", linewidth=1.2)
        handles.append(Line2D([0], [0], color="navy", linewidth=1.2,
                              label="MARTA Reach zones"))
    if equity is not None:
        equity.boundary.plot(ax=ax, color="green", linewidth=1.2, linestyle="--")
        handles.append(Line2D([0], [0], color="green", linewidth=1.2,
                              linestyle="--", label="ATLDOT equity zones"))
    ax.legend(handles=handles, loc="upper right")
    ax.set_title("MARTA Reach + equity zones vs lowest-income tracts")
    ax.axis("off")
    fig.tight_layout()
    fig.savefig(C.MAPS_DIR / "reach_zones_vs_low_income.png", dpi=300)
    plt.close(fig)
    print("[07] reach_zones_vs_low_income.png")


# ---------------------------------------------------------------------------
# Map 5 — Population density (bottom quartile mask) + MARTA rail + Reach zones
# ---------------------------------------------------------------------------
def map_population_transit_reach(tracts, rail_routes, stops, reach):
    """Population density of bottom-income tracts + MARTA rail + Reach zones.

    Layer order (bottom → top):
      1. All tract outlines (neutral base)
      2. Bottom-quartile population density fill (Blues, no internal borders)
      3. Outer perimeter of the bottom-quartile mask
      4. Rail route lines
      5. MARTA Reach zone fills + boundaries
      6. Rail station dots
    """
    if "population_total" not in tracts.columns:
        print("[07] skip population-transit-reach map (no population_total)")
        return

    # Build bottom-quartile mask with population density
    low = tracts[tracts["income_quartile"] == "Q1_low"].copy()
    tracts_m = low.to_crs(C.METRIC_CRS)
    low["area_km2"] = tracts_m.geometry.area / 1e6
    low["pop_density_km2"] = (
        low["population_total"] / low["area_km2"]
    ).replace([np.inf, -np.inf], np.nan)

    fig, ax = plt.subplots(figsize=(11, 11))

    # 1. All tract outlines — very thin neutral base
    tracts.plot(ax=ax, color="#f5f5f5", edgecolor="#dddddd",
                linewidth=0.1, zorder=1)

    # 2. Bottom-quartile pop density fill — no internal borders
    if not low.empty and low["pop_density_km2"].notna().any():
        low.plot(
            column="pop_density_km2",
            cmap="Blues",
            scheme="quantiles",
            k=4,
            legend=False,
            ax=ax,
            alpha=0.55,
            edgecolor="none",
            linewidth=0.0,
            zorder=2,
            missing_kwds={"color": "none"},
        )
        # 3. Outer perimeter only
        outer = gpd.GeoDataFrame(
            geometry=[low.union_all()
                      if hasattr(low, "union_all")
                      else low.geometry.unary_union],
            crs=low.crs,
        )
        outer.boundary.plot(ax=ax, color="#1a6eb5", linewidth=0.9, zorder=3)

        sm = plt.cm.ScalarMappable(
            cmap="Blues",
            norm=mcolors.Normalize(
                vmin=low["pop_density_km2"].quantile(0.05),
                vmax=low["pop_density_km2"].quantile(0.95),
            ),
        )
        sm.set_array([])
        cb = fig.colorbar(sm, ax=ax, shrink=0.28, pad=0.01, aspect=20)
        cb.set_label("Pop. density / km²\n(bottom income quartile)", fontsize=8)

    # 4. Rail routes
    if rail_routes is not None and not rail_routes.empty:
        rail_routes.plot(ax=ax, color="#8b0000", linewidth=2.0,
                         alpha=0.95, zorder=4)

    # 5. MARTA Reach zones — semi-transparent fill + bold boundary
    if reach is not None and not reach.empty:
        reach.plot(ax=ax, color="#ff7f00", alpha=0.20,
                   edgecolor="none", linewidth=0.0, zorder=5)
        reach.boundary.plot(ax=ax, color="#ff7f00", linewidth=1.8,
                            zorder=5)

    # 6. Rail stations
    if stops is not None:
        rail_stops = stops[stops["mode"] == "rail"]
        if not rail_stops.empty:
            rail_stops.plot(ax=ax, color="#8b0000", markersize=24,
                            edgecolor="white", linewidth=0.6, zorder=6)

    # Legend
    handles = [
        Patch(facecolor="#4a90d9", alpha=0.55,
              label="Pop. density — bottom income quartile (<25th pct)"),
        Line2D([0], [0], color="#8b0000", linewidth=2.0,
               label="MARTA rail route"),
        Line2D([0], [0], marker="o", color="none",
               markerfacecolor="#8b0000", markeredgecolor="white",
               markersize=8, label="Rail station"),
        Patch(facecolor="#ff7f00", alpha=0.20,
              edgecolor="#ff7f00", linewidth=1.5,
              label="MARTA Reach zone"),
    ]
    ax.legend(handles=handles, loc="upper left", fontsize=8)

    ax.set_title(
        "Population density (lowest-income tracts), MARTA rail & Reach zones\n"
        "— City of Atlanta",
        fontsize=11, pad=10,
    )
    ax.axis("off")
    fig.tight_layout()
    fig.savefig(C.MAPS_DIR / "population_transit_reach.png", dpi=300)
    plt.close(fig)
    print("[07] population_transit_reach.png")


# ---------------------------------------------------------------------------
# Map 6 — Scooter availability status (stale / abandoned / disabled)
# ---------------------------------------------------------------------------

# Thresholds for classifying how long ago a scooter last reported.
# GBFS devices ping every 1-5 min when active; anything older is suspicious.
_STALE_HOURS = 2      # 2–24 h since last report  → stale (possibly dead battery)
_ABANDONED_HOURS = 24 # >24 h since last report   → abandoned / broken
_LOW_BATTERY_M = 1000 # range < 1 km              → effectively unusable


def _classify_scooter(row, snapshot_ts: float) -> str:
    """Return a status label for one scooter row."""
    if row.get("is_disabled"):
        return "disabled"
    lr = row.get("last_reported")
    if lr is not None:
        hours_ago = (snapshot_ts - float(lr)) / 3600
        if hours_ago > _ABANDONED_HOURS:
            return "abandoned"
        if hours_ago > _STALE_HOURS:
            return "stale"
    rng = row.get("current_range_meters")
    if rng is not None and float(rng) < _LOW_BATTERY_M:
        return "low_battery"
    return "active"


STATUS_COLORS = {
    "active":      "#2ecc71",   # green
    "stale":       "#f39c12",   # amber
    "abandoned":   "#e74c3c",   # red
    "low_battery": "#9b59b6",   # purple
    "disabled":    "#555555",   # dark grey
}
STATUS_SIZES = {
    "active": 3, "stale": 8, "abandoned": 12, "low_battery": 8, "disabled": 8,
}
STATUS_ORDER = ["abandoned", "disabled", "low_battery", "stale", "active"]


def map_scooter_availability_status(tracts, scooters, disabled, rail_routes, stops):
    """Plot every scooter coloured by its availability/staleness status.

    active      last reported < 2 h ago and battery > 1 km
    stale       last reported 2–24 h ago (possible dead battery / unmoved)
    abandoned   last reported > 24 h ago (likely broken or truly abandoned)
    low_battery current_range_meters < 1 km
    disabled    operator-flagged out of service
    """
    if scooters is None or scooters.empty:
        print("[07] skip availability status map (no scooter snapshot)")
        return

    # Merge available + disabled into one frame for classification
    frames = [scooters]
    if disabled is not None and not disabled.empty:
        frames.append(disabled)
    all_scoot = gpd.GeoDataFrame(
        pd.concat(frames, ignore_index=True), crs=scooters.crs
    )

    # Determine snapshot time: use max last_reported as a proxy if snapshot_ts
    # column is missing (backwards compat with old snapshots).
    if "snapshot_ts" in all_scoot.columns:
        snapshot_ts = float(all_scoot["snapshot_ts"].max())
    elif "last_reported" in all_scoot.columns:
        snapshot_ts = float(all_scoot["last_reported"].max())
    else:
        print("[07] skip availability map — re-run 03_fetch_scooter_gbfs.py "
              "to capture last_reported field.")
        return

    all_scoot["status"] = all_scoot.apply(
        lambda r: _classify_scooter(r, snapshot_ts), axis=1
    )

    # Prefer hours_since_moved (position-change based — true "last ridden")
    # over hours_since_reported (comms-based) when available.
    if (
        "hours_since_moved" in all_scoot.columns
        and all_scoot["hours_since_moved"].notna().any()
    ):
        all_scoot["hours_idle"] = all_scoot["hours_since_moved"]
        idle_label = "since last ridden (position change)"
    elif "hours_since_reported" in all_scoot.columns:
        all_scoot["hours_idle"] = all_scoot["hours_since_reported"]
        idle_label = "since last reported (comms)"
    elif "last_reported" in all_scoot.columns:
        all_scoot["hours_idle"] = (
            (snapshot_ts - all_scoot["last_reported"]) / 3600
        ).round(2)
        idle_label = "since last reported (comms)"
    else:
        all_scoot["hours_idle"] = None
        idle_label = ""

    counts = all_scoot["status"].value_counts()
    total = len(all_scoot)

    fig, ax = plt.subplots(figsize=(11, 11))
    tracts.plot(ax=ax, color="#f5f5f5", edgecolor="#dddddd", linewidth=0.1, zorder=1)

    if rail_routes is not None and not rail_routes.empty:
        rail_routes.plot(ax=ax, color="#cccccc", linewidth=1.2, alpha=0.7, zorder=2)

    has_hours = (
        "hours_idle" in all_scoot.columns
        and all_scoot["hours_idle"].notna().any()
    )

    if has_hours:
        hrs = all_scoot["hours_idle"].clip(upper=120).fillna(120)
        active_mask = hrs <= _STALE_HOURS
        inactive_mask = ~active_mask

        # Active scooters — faded green, small, pushed to background
        if active_mask.any():
            ax.scatter(
                all_scoot.loc[active_mask].geometry.x,
                all_scoot.loc[active_mask].geometry.y,
                c="#2ecc71", s=5, alpha=0.30, linewidths=0, zorder=4,
            )

        # Stale / abandoned — full continuous gradient, larger, in front
        norm = mcolors.Normalize(vmin=_STALE_HOURS, vmax=120)
        cmap = plt.cm.YlOrRd       # yellow=stale, deep red=abandoned
        sc = ax.scatter(
            all_scoot.loc[inactive_mask].geometry.x,
            all_scoot.loc[inactive_mask].geometry.y,
            c=hrs[inactive_mask], cmap=cmap, norm=norm,
            s=18, alpha=0.90, linewidths=0.3,
            edgecolors="white", zorder=5,
        )
        cb = fig.colorbar(sc, ax=ax, shrink=0.35, pad=0.01, aspect=22)
        cb.set_label(f"Hours {idle_label} — inaccessible only", fontsize=8)
        cb.set_ticks([_STALE_HOURS, 24, 48, 120])
        cb.set_ticklabels([f"{_STALE_HOURS} h\n(stale)", "24 h", "48 h",
                           "120 h+\n(abandoned)"])
    else:
        # Fallback: discrete category colours (no last_reported field).
        for status in STATUS_ORDER:
            subset = all_scoot[all_scoot["status"] == status]
            if subset.empty:
                continue
            subset.plot(ax=ax, color=STATUS_COLORS[status],
                        markersize=STATUS_SIZES[status],
                        alpha=0.75,
                        zorder=3 + STATUS_ORDER.index(status))

    if stops is not None:
        rail_stops = stops[stops["mode"] == "rail"]
        if not rail_stops.empty:
            rail_stops.plot(ax=ax, color="#333333", markersize=20,
                            edgecolor="white", linewidth=0.5, zorder=10)

    # Annotate the most abandoned scooters with their idle time label.
    if has_hours:
        worst = all_scoot[all_scoot["hours_idle"] >= _ABANDONED_HOURS].copy()
        worst = worst.sort_values("hours_idle", ascending=False).head(30)
        for _, row in worst.iterrows():
            h = row["hours_idle"]
            label = (f"{h/24:.1f}d" if h >= 48 else f"{h:.0f}h")
            ax.annotate(
                label,
                xy=(row.geometry.x, row.geometry.y),
                xytext=(4, 4), textcoords="offset points",
                fontsize=5.5, color="#8b0000", fontweight="bold",
                zorder=11,
            )

    # Summary legend
    handles = []
    if has_hours:
        med_hrs = all_scoot["hours_idle"].median()
        inaccessible = all_scoot[all_scoot["hours_idle"] > _STALE_HOURS]
        handles += [
            Patch(facecolor="#2ecc71", alpha=0.30,
                  label=f"Active  (<{_STALE_HOURS} h, faded)  "
                        f"n={counts.get('active',0):,}"),
            Patch(facecolor="#f39c12",
                  label=f"Stale  ({_STALE_HOURS}–{_ABANDONED_HOURS} h)  "
                        f"n={counts.get('stale',0):,}"),
            Patch(facecolor="#e74c3c",
                  label=f"Abandoned  (>{_ABANDONED_HOURS} h)  "
                        f"n={counts.get('abandoned',0):,}"),
            Line2D([0], [0], marker="", color="none",
                   label=f"Median idle: {med_hrs:.1f} h"),
            Line2D([0], [0], marker="", color="none",
                   label=f"Inaccessible: {len(inaccessible):,} "
                         f"({100*len(inaccessible)/total:.1f}%)"),
            Line2D([0], [0], marker="", color="none",
                   label=f"Signal: {idle_label}"),
        ]
    else:
        handles = [
            Line2D([0], [0], marker="o", color="none",
                   markerfacecolor=STATUS_COLORS[s], markersize=8,
                   label=f"{s.replace('_',' ').title()} (n={counts.get(s,0):,})")
            for s in STATUS_ORDER if counts.get(s, 0) > 0
        ]
    handles.append(Line2D([0], [0], marker="o", color="none",
                          markerfacecolor="#333333", markeredgecolor="white",
                          markersize=8, label="Rail station"))
    ax.legend(handles=handles, loc="upper left", fontsize=8)

    stale_pct = 100 * (counts.get("stale", 0) + counts.get("abandoned", 0) +
                       counts.get("disabled", 0) + counts.get("low_battery", 0)) / total
    ax.set_title(
        f"E-scooter idle time ({idle_label}) — City of Atlanta\n"
        f"{stale_pct:.1f}% of {total:,} scooters inaccessible "
        f"(stale / abandoned / disabled / low battery)",
        fontsize=11, pad=10,
    )
    ax.axis("off")
    fig.tight_layout()
    fig.savefig(C.MAPS_DIR / "scooter_availability_status.png", dpi=300)
    plt.close(fig)
    print("[07] scooter_availability_status.png")


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------
def main():
    tracts = _load("tract_gap_metrics.geojson")
    if tracts is None:
        raise SystemExit("[07] Run 06_analyze_gaps.py first (need tract_gap_metrics).")
    stops = _load("marta_stops.geojson")
    scooters = _load("scooters_latest.geojson")
    disabled = _load("scooters_disabled_latest.geojson")
    rail_routes = _load("marta_routes_rail.geojson")
    bus_routes = _load("marta_routes_bus.geojson")
    reach = _load("marta_reach_zones.geojson")
    equity = _load("atldot_equity_zones.geojson")

    if rail_routes is None or bus_routes is None:
        print(
            "[07] Route lines not found — re-run 01_fetch_marta_gtfs.py first "
            "to extract shapes. Map 3 will still render without route overlays."
        )

    map_income_vs_rail(tracts, stops)
    map_population_density(tracts)
    map_scooter_transit_heatmap(tracts, scooters, rail_routes, bus_routes, stops)
    map_reach_vs_low_income(tracts, reach, equity)
    map_population_transit_reach(tracts, rail_routes, stops, reach)
    map_scooter_availability_status(tracts, scooters, disabled, rail_routes, stops)
    print(f"[07] All maps written to {C.MAPS_DIR}")


if __name__ == "__main__":
    main()
