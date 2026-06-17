"""
02_build_maps.py — Interactive isochrone & hub placement maps.

Produces five HTML files in outputs/maps/:

  01_isochrone_before.html
      Walking-time isochrone rings around MARTA stops (bus + rail).
      Shows how much of Atlanta is within 5 / 10 / 15 / 20+ minutes of a stop.

  02_hub_placement.html
      Proposed hub locations overlaid on bike lanes, bus stops, and rail.
      800 m radius walksheds per hub.
      Hubs coloured by stop type (rail vs bus) and annotated with metadata.

  03_isochrone_after.html
      Same isochrone computation but using hubs + MARTA stops combined.
      Illustrates the coverage gain from hub deployment.

  04_comparison_dashboard.html
      Side-by-side summary card with coverage statistics and a map legend.

  05_population_density_income.html
      Census-tract population density choropleth (people/km²) with toggleable
      income-quartile filter layers (Q1_low … Q4_high), plus hubs and rail.

Run:
    python scripts/02_build_maps.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import folium
import geopandas as gpd
import numpy as np
import pandas as pd
from folium.plugins import MeasureControl, MiniMap
from shapely.ops import unary_union

sys.path.insert(0, str(Path(__file__).resolve().parent))
import config as C

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _load_required(path: Path, label: str) -> gpd.GeoDataFrame:
    if not path.exists():
        raise FileNotFoundError(f"{label} not found: {path}")
    return gpd.read_file(path)


def _isochrone_rings(
    points_gdf: gpd.GeoDataFrame,
    radii_m: list[int],
    crs: str = C.METRIC_CRS,
) -> list[dict]:
    """
    Build concentric isochrone ring polygons (in WGS84) from a set of points
    using straight-line radius buffers.
    """
    pts_proj = points_gdf.to_crs(crs)

    # Use fixed walking-time labels keyed to the four standard radii
    _nice = {400: 5, 800: 10, 1200: 15, 1600: 20}
    prev_min = 0
    labels = []
    for r in radii_m:
        t = _nice.get(r, round(r / C.WALK_SPEED_M_PER_MIN))
        labels.append(f"{prev_min}–{t} min")
        prev_min = t
    labels.append(f">{prev_min} min")

    colors = [
        "#1a9850",  # deep green    (0 – 5 min)
        "#91cf60",  # light green   (5 – 10 min)
        "#fee08b",  # yellow        (10 – 15 min)
        "#fc8d59",  # orange        (15 – 20 min)
        "#d73027",  # red           (> 20 min)
    ]

    # Build cumulative union at each radius
    unions = []
    for r in radii_m:
        u = unary_union(pts_proj.geometry.buffer(r))
        unions.append(u)

    # Clip to Atlanta boundary (use tract union if available)
    try:
        if C.ATLANTA_TRACTS_FILE.exists():
            _tracts = gpd.read_file(C.ATLANTA_TRACTS_FILE).to_crs(crs)
            atlanta_boundary = unary_union(_tracts.geometry)
        elif C.TRACT_GAPS_FILE.exists():
            _tracts = gpd.read_file(C.TRACT_GAPS_FILE).to_crs(crs)
            atlanta_boundary = unary_union(_tracts.geometry)
        else:
            # Fallback: bounding box via a projected GeoDataFrame
            from shapely.geometry import box as _box
            dummy_pts = gpd.GeoDataFrame(
                geometry=gpd.points_from_xy(
                    [C.ATLANTA_BBOX[0], C.ATLANTA_BBOX[2]],
                    [C.ATLANTA_BBOX[1], C.ATLANTA_BBOX[3]],
                ), crs=C.WGS84
            ).to_crs(crs)
            coords = [(g.x, g.y) for g in dummy_pts.geometry]
            atlanta_boundary = _box(coords[0][0], coords[0][1],
                                    coords[1][0], coords[1][1])
    except Exception:
        from shapely.geometry import box as _box
        atlanta_boundary = _box(-1e6, -1e6, 1e6, 1e6)  # very large fallback

    rings = []

    def _proj_to_wgs84(geom):
        """Convert a Shapely geometry from metric CRS back to WGS84."""
        _dummy = gpd.GeoDataFrame(geometry=[geom], crs=crs)
        return _dummy.to_crs(C.WGS84).geometry.iloc[0]

    prev = None
    for i, (label, color, union) in enumerate(
        zip(labels, colors, [*unions, None])
    ):
        if i == 0:
            ring_proj = unions[0].intersection(atlanta_boundary)
        elif i < len(radii_m):
            ring_proj = unions[i].difference(unions[i-1])
            ring_proj = ring_proj.intersection(atlanta_boundary)
        else:
            # "beyond" zone: atlanta minus largest union
            ring_proj = atlanta_boundary.difference(unions[-1])

        if ring_proj is None or ring_proj.is_empty:
            continue

        ring_wgs84 = _proj_to_wgs84(ring_proj)
        rings.append({
            "label":    label,
            "color":    color,
            "geometry": ring_wgs84,
        })

    # Return innermost-last so they draw on top
    return rings


def _add_isochrone_rings(m: folium.Map, rings: list[dict], layer_name: str) -> None:
    """Add isochrone rings as a FeatureGroup to a folium map."""
    fg = folium.FeatureGroup(name=layer_name, show=True)
    for ring in reversed(rings):  # outermost first (drawn under inner rings)
        geom = ring["geometry"]
        gjson = {"type": "Feature",
                 "geometry": geom.__geo_interface__,
                 "properties": {}}
        folium.GeoJson(
            gjson,
            style_function=lambda x, c=ring["color"]: {
                "fillColor":   c,
                "color":       "#555",
                "weight":      0.5,
                "fillOpacity": 0.40,
            },
            tooltip=ring["label"],
        ).add_to(fg)
    fg.add_to(m)


def _add_legend(m: folium.Map, rings: list[dict], title: str) -> None:
    """Add an HTML legend to the map."""
    items_html = "".join(
        f'<li><span style="background:{r["color"]};width:16px;height:16px;'
        f'display:inline-block;margin-right:6px;opacity:0.7;border:1px solid #555;'
        f'vertical-align:middle;"></span>{r["label"]}</li>'
        for r in rings
    )
    legend_html = f"""
    <div style="position:fixed;bottom:30px;left:30px;z-index:1000;
         background:white;padding:12px 16px;border-radius:8px;
         box-shadow:0 2px 8px rgba(0,0,0,0.3);font-family:sans-serif;font-size:13px;">
      <b style="font-size:14px;">{title}</b><br>
      <ul style="list-style:none;padding:0;margin:6px 0 0 0;">{items_html}</ul>
      <small style="color:#666;">Walking speed: 5 km/h</small>
    </div>
    """
    m.get_root().html.add_child(folium.Element(legend_html))


def _base_map() -> folium.Map:
    """Create a base folium map centred on Atlanta."""
    m = folium.Map(
        location=C.ATLANTA_CENTER,
        zoom_start=12,
        tiles="CartoDB positron",
        control_scale=True,
    )
    MeasureControl(position="topright").add_to(m)
    MiniMap(toggle_display=True).add_to(m)
    return m


def _prepare_tract_density(tracts: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
    """
    Add population density (people/km²) to census tracts.
    Mirrors value/scripts/07_make_maps.py::map_population_density.
    """
    if "population_total" not in tracts.columns:
        raise ValueError("tracts missing population_total column")

    tracts = tracts.copy()
    tracts_m = tracts.to_crs(C.METRIC_CRS)
    tracts["area_km2"] = tracts_m.geometry.area / 1e6
    tracts["pop_density_km2"] = (
        pd.to_numeric(tracts["population_total"], errors="coerce") / tracts["area_km2"]
    ).replace([np.inf, -np.inf], np.nan)
    return tracts.to_crs(C.WGS84)


def _density_color(value: float | None, vmin: float, vmax: float) -> str:
    """Map a density value to a YlOrRd hex colour."""
    if value is None or (isinstance(value, float) and np.isnan(value)):
        return "#f5f5f5"
    if vmax <= vmin:
        t = 0.5
    else:
        t = max(0.0, min(1.0, (float(value) - vmin) / (vmax - vmin)))
    colors = C.POP_DENSITY_COLORS
    idx = int(round(t * (len(colors) - 1)))
    return colors[idx]


def _density_style_fn(vmin: float, vmax: float):
    """Return a GeoJson style_function for population density."""
    def _style(feature):
        val = feature.get("properties", {}).get("pop_density_km2")
        return {
            "fillColor":   _density_color(val, vmin, vmax),
            "color":       "white",
            "weight":      0.25,
            "fillOpacity": 0.78,
        }
    return _style


def _add_density_choropleth_layer(
    m: folium.Map,
    tracts: gpd.GeoDataFrame,
    layer_name: str,
    *,
    show: bool,
    vmin: float,
    vmax: float,
    income_filter: str | None = None,
) -> None:
    """Add a population-density GeoJson layer, optionally filtered by income quartile."""
    if income_filter is None:
        subset = tracts
    else:
        subset = tracts[tracts["income_quartile"].astype(str) == income_filter]

    fg = folium.FeatureGroup(name=layer_name, show=show)

    # Neutral outline for tracts outside the active income filter
    if income_filter is not None:
        outside = tracts[tracts["income_quartile"].astype(str) != income_filter]
        if not outside.empty:
            folium.GeoJson(
                outside.__geo_interface__,
                style_function=lambda x: {
                    "fillColor": "#f5f5f5",
                    "color": "#dddddd",
                    "weight": 0.15,
                    "fillOpacity": 0.35,
                },
            ).add_to(fg)

    tooltip_fields = ["GEOID", "population_total", "pop_density_km2"]
    tooltip_aliases = ["Tract", "Population", "Density / km²"]
    if "median_hh_income" in subset.columns:
        tooltip_fields.append("median_hh_income")
        tooltip_aliases.append("Median HH income ($)")
    if "income_quartile" in subset.columns:
        tooltip_fields.append("income_quartile")
        tooltip_aliases.append("Income group")

    if not subset.empty:
        folium.GeoJson(
            subset.__geo_interface__,
            style_function=_density_style_fn(vmin, vmax),
            tooltip=folium.GeoJsonTooltip(
                fields=tooltip_fields,
                aliases=tooltip_aliases,
                localize=True,
            ),
        ).add_to(fg)

    fg.add_to(m)


def _add_density_legend(m: folium.Map, vmin: float, vmax: float) -> None:
    """Add a YlOrRd density legend to the map."""
    colors = C.POP_DENSITY_COLORS
    n = len(colors)
    steps = []
    for i, c in enumerate(colors):
        lo = vmin + (vmax - vmin) * i / n
        hi = vmin + (vmax - vmin) * (i + 1) / n
        steps.append(
            f'<div style="display:flex;align-items:center;margin:2px 0;">'
            f'<span style="background:{c};width:22px;height:14px;display:inline-block;'
            f'margin-right:6px;border:1px solid #ccc;"></span>'
            f'<span>{lo:,.0f}–{hi:,.0f}</span></div>'
        )
    legend_html = f"""
    <div style="position:fixed;bottom:30px;left:30px;z-index:1000;
         background:white;padding:12px 16px;border-radius:8px;
         box-shadow:0 2px 8px rgba(0,0,0,0.3);font-family:sans-serif;font-size:12px;">
      <b style="font-size:14px;">Population density</b><br>
      <small style="color:#666;">people / km² (census tracts)</small>
      {''.join(reversed(steps))}
    </div>
    """
    m.get_root().html.add_child(folium.Element(legend_html))


# ---------------------------------------------------------------------------
# Map 1 — Isochrone BEFORE hubs
# ---------------------------------------------------------------------------

def map_isochrone_before(
    stops: gpd.GeoDataFrame,
    out_path: Path,
) -> None:
    print("  [map1] Building isochrone-before map …")
    m = _base_map()

    radii = [400, 800, 1200, 1600]
    rings = _isochrone_rings(stops, radii)
    _add_isochrone_rings(m, rings, "Walking time to MARTA stop")

    # Rail stations
    if "mode" in stops.columns:
        rail_mask = stops["mode"].astype(str).str.lower().isin(["rail", "subway", "metro"])
    elif "stop_name" in stops.columns:
        rail_mask = stops["stop_name"].str.upper().str.contains("STATION", na=False)
    else:
        rail_mask = pd.Series([False] * len(stops), index=stops.index)
    rail_stops = stops[rail_mask]
    bus_stops  = stops[~rail_mask]

    # Bus stops (small)
    bus_fg = folium.FeatureGroup(name="Bus stops", show=False)
    for _, row in bus_stops.iterrows():
        folium.CircleMarker(
            location=[row.geometry.y, row.geometry.x],
            radius=3, color="#4a90d9", fill=True,
            fill_color="#4a90d9", fill_opacity=0.6,
            weight=1,
            tooltip=row.get("stop_name", "Bus stop"),
        ).add_to(bus_fg)
    bus_fg.add_to(m)

    # Rail stations (prominent)
    rail_fg = folium.FeatureGroup(name="Rail stations", show=True)
    for _, row in rail_stops.iterrows():
        folium.Marker(
            location=[row.geometry.y, row.geometry.x],
            icon=folium.Icon(color="black", icon="train", prefix="fa"),
            tooltip=row.get("stop_name", "Rail station"),
        ).add_to(rail_fg)
    rail_fg.add_to(m)

    folium.LayerControl(collapsed=False).add_to(m)
    _add_legend(m, rings, "Walking Time to MARTA")

    # Coverage note
    total = len(stops)
    note_html = f"""
    <div style="position:fixed;top:10px;right:10px;z-index:1000;
         background:white;padding:10px 14px;border-radius:8px;
         box-shadow:0 2px 8px rgba(0,0,0,0.3);font-family:sans-serif;font-size:12px;max-width:220px;">
      <b>Current State</b><br>
      MARTA stops: {total:,} (bus + rail)<br>
      Deep green = walkable in &lt;5 min<br>
      Red = &gt;20 min walk to any stop
    </div>
    """
    m.get_root().html.add_child(folium.Element(note_html))

    m.save(str(out_path))
    print(f"    → {out_path}")


# ---------------------------------------------------------------------------
# Map 2 — Hub placement
# ---------------------------------------------------------------------------

def _hub_placement_guide_html(
    hubs: gpd.GeoDataFrame,
    stops: gpd.GeoDataFrame,
) -> str:
    """Build the demo guide panel HTML for the hub placement map."""
    n_hubs = len(hubs)
    n_rail = int(hubs["is_rail"].sum()) if "is_rail" in hubs.columns else 0
    n_bus = n_hubs - n_rail
    n_lane = int(
        (hubs.get("candidate_type", pd.Series(["stop"] * n_hubs)) == "bike_lane").sum()
    ) if "candidate_type" in hubs.columns else 0

    walk_m = C.WALK_10MIN_M
    walk_min = round(walk_m / C.WALK_SPEED_M_PER_MIN)

    return f"""
    <div style="position:fixed;top:50%;left:30px;transform:translateY(-50%);z-index:1000;
         background:white;padding:14px 16px;border-radius:8px;
         box-shadow:0 2px 10px rgba(0,0,0,0.25);font-family:sans-serif;
         font-size:12px;line-height:1.45;max-width:340px;max-height:85vh;overflow-y:auto;">
      <b style="font-size:15px;">Atlanta First/Last-Mile Hub Plan</b>
      <p style="margin:8px 0 0 0;color:#333;">
        Proposed e-scooter and bike-share hub sites that connect residents to
        MARTA within a <b>{walk_min}-minute walk</b> ({walk_m} m radius at
        {C.WALK_SPEED_M_PER_MIN * 60 / 1000:.0f} km/h).
        Each hub is sized for at least {C.MIN_SCOOTERS_PER_HUB} shared devices.
      </p>

      <p style="margin:10px 0 4px 0;font-weight:bold;">Reading the map</p>
      <ul style="margin:0;padding-left:18px;color:#333;">
        <li><b>Blue bike icons</b> — proposed hub locations (click for details)</li>
        <li><b>Light blue circles</b> — {walk_min}-min walk service area per hub</li>
        <li><b>Solid blue lines</b> — existing bike lanes and trails</li>
        <li><b>Train icons</b> — MARTA rail stations</li>
        <li>Use the layer control (top-right) to toggle bus stops and bike layers</li>
      </ul>

      <details style="margin-top:10px;">
        <summary style="cursor:pointer;font-weight:bold;color:#2c7bb6;">
          How hubs were selected
        </summary>
        <ol style="margin:8px 0 0 0;padding-left:18px;color:#333;">
          <li style="margin-bottom:6px;">
            <b>Build candidates</b> — Start from all {len(stops):,} MARTA bus and
            rail stops. Add offset points on nearby bike lanes (within
            {C.BIKE_PROXIMITY_M} m of a stop) so hubs can sit on safe cycling
            infrastructure, not only at the curb.
          </li>
          <li style="margin-bottom:6px;">
            <b>Model demand</b> — Lay a {C.GRID_SPACING_M} m population grid
            across Atlanta census tracts. Residents in lowest-income (Q1) tracts
            count double so underserved areas are prioritised.
          </li>
          <li style="margin-bottom:6px;">
            <b>Greedy max-coverage</b> — One hub at a time, pick the candidate
            that serves the most people not yet within {walk_m} m of any chosen
            hub or stop. Stop at {C.TARGET_COVERAGE:.0%} population coverage or
            {C.MAX_HUBS} hubs, whichever comes first.
          </li>
          <li style="margin-bottom:6px;">
            <b>Tie-breakers</b> — When two sites cover similar population,
            prefer rail stations, then stops closest to bike lanes.
          </li>
          <li>
            <b>Annotate</b> — Each hub records nearest MARTA stop, distance to
            bike infrastructure, and estimated residents within the walkshed.
          </li>
        </ol>
      </details>

      <p style="margin:12px 0 4px 0;font-weight:bold;">This run</p>
      <ul style="margin:0;padding-left:18px;color:#333;">
        <li><b>{n_hubs:,}</b> hubs ({n_rail} at rail, {n_bus} at bus stops
            {f', {n_lane} on bike-lane offsets' if n_lane else ''})</li>
        <li><b>{len(stops):,}</b> MARTA stops in the network</li>
      </ul>

      <p style="margin:10px 0 0 0;color:#666;font-size:11px;">
        Data: MARTA GTFS, U.S. Census ACS tracts, ARC Active Transportation
        Inventory (2025). See maps 01 and 03 for before/after walk-time coverage.
      </p>
    </div>
    """


def map_hub_placement(
    stops:      gpd.GeoDataFrame,
    hubs:       gpd.GeoDataFrame,
    bike_lanes: gpd.GeoDataFrame | None,
    out_path:   Path,
) -> None:
    print("  [map2] Building hub placement map …")
    m = _base_map()

    # Bike lanes
    if bike_lanes is not None and not bike_lanes.empty:
        bl_exist = bike_lanes[
            bike_lanes.get("status", pd.Series(["Existing"] * len(bike_lanes)))
            .astype(str).str.contains("Exist|exist", na=True)
        ]
        bl_prop = bike_lanes[
            bike_lanes.get("status", pd.Series(["Unknown"] * len(bike_lanes)))
            .astype(str).str.contains("Fund|Prop|Plan|prop|fund|plan", na=False)
        ]

        if not bl_exist.empty:
            fg_e = folium.FeatureGroup(name="Existing bike lanes", show=True)
            folium.GeoJson(
                bl_exist.__geo_interface__,
                style_function=lambda x: {
                    "color": C.BIKE_EXIST_COLOR, "weight": 2.5, "opacity": 0.8
                },
                tooltip=folium.GeoJsonTooltip(["facility", "status"] if "facility" in bl_exist.columns else []),
            ).add_to(fg_e)
            fg_e.add_to(m)

        if not bl_prop.empty:
            fg_p = folium.FeatureGroup(name="Proposed/funded bike lanes", show=True)
            folium.GeoJson(
                bl_prop.__geo_interface__,
                style_function=lambda x: {
                    "color": C.BIKE_PROP_COLOR, "weight": 2, "opacity": 0.7,
                    "dashArray": "6 4",
                },
                tooltip=folium.GeoJsonTooltip(["facility", "status"] if "facility" in bl_prop.columns else []),
            ).add_to(fg_p)
            fg_p.add_to(m)

    # MARTA stops (background context)
    stop_fg = folium.FeatureGroup(name="MARTA bus stops", show=False)
    if "mode" in stops.columns:
        rail_mask2 = stops["mode"].astype(str).str.lower().isin(["rail", "subway", "metro"])
    else:
        rail_mask2 = stops.get("stop_name", pd.Series([""] * len(stops))).str.upper().str.contains(
            "STATION|RAIL", na=False
        )
    for _, row in stops[~rail_mask2].iterrows():
        folium.CircleMarker(
            location=[row.geometry.y, row.geometry.x],
            radius=3, color="#888", fill=True, fill_color="#888",
            fill_opacity=0.5, weight=1,
            tooltip=row.get("stop_name", "Bus stop"),
        ).add_to(stop_fg)
    stop_fg.add_to(m)

    rail_fg = folium.FeatureGroup(name="Rail stations", show=True)
    for _, row in stops[rail_mask2].iterrows():
        folium.Marker(
            location=[row.geometry.y, row.geometry.x],
            icon=folium.Icon(color="black", icon="train", prefix="fa"),
            tooltip=row.get("stop_name", "Rail"),
        ).add_to(rail_fg)
    rail_fg.add_to(m)

    # Hub walksheds (10-min walk radius)
    walkshed_fg = folium.FeatureGroup(
        name=f"Hub walksheds ({C.WALK_10MIN_M} m)", show=True
    )
    for _, row in hubs.iterrows():
        folium.Circle(
            location=[row.geometry.y, row.geometry.x],
            radius=C.WALK_10MIN_M,
            color=C.HUB_COLOR, fill=True,
            fill_color=C.HUB_COLOR, fill_opacity=0.08,
            weight=1,
        ).add_to(walkshed_fg)
    walkshed_fg.add_to(m)

    # Hub markers
    hub_fg = folium.FeatureGroup(name="Proposed hubs", show=True)
    for _, row in hubs.iterrows():
        pop = row.get("pop_within_800m", 0)
        bd  = row.get("bike_dist_m", None)
        ds  = row.get("dist_to_stop_m", None)
        sn  = row.get("stop_name", "–")
        hid = row.get("hub_id", "HUB")
        rt  = row.get("rationale", "")
        is_rail = bool(row.get("is_rail", False))

        walk_r = row.get("walk_radius_m", C.WALK_10MIN_M)
        tooltip_html = (
            f"<b>{hid}</b><br>"
            f"Stop: {sn}<br>"
            f"Type: {'🚇 Rail' if is_rail else '🚌 Bus'}<br>"
            f"Bike lane: {f'{bd:.0f} m' if bd is not None and np.isfinite(bd) else 'N/A'}<br>"
            f"Nearest stop: {f'{ds} m' if ds is not None else 'N/A'}<br>"
            f"Pop within {walk_r:.0f} m: {pop:,}<br>"
            f"<i style='color:#666'>{rt}</i>"
        )

        icon_color = "darkblue" if is_rail else "blue"
        folium.Marker(
            location=[row.geometry.y, row.geometry.x],
            icon=folium.Icon(color=icon_color, icon="bicycle", prefix="fa"),
            tooltip=folium.Tooltip(tooltip_html),
            popup=folium.Popup(tooltip_html, max_width=280),
        ).add_to(hub_fg)
    hub_fg.add_to(m)

    folium.LayerControl(collapsed=False).add_to(m)

    walk_min = round(C.WALK_10MIN_M / C.WALK_SPEED_M_PER_MIN)

    # Demo guide (left middle) + symbol legend (bottom-left)
    m.get_root().html.add_child(
        folium.Element(_hub_placement_guide_html(hubs, stops))
    )

    legend_html = f"""
    <div style="position:fixed;bottom:30px;left:30px;z-index:1000;
         background:white;padding:12px 16px;border-radius:8px;
         box-shadow:0 2px 8px rgba(0,0,0,0.3);font-family:sans-serif;font-size:12px;">
      <b style="font-size:14px;">Map Legend</b><br>
      <ul style="list-style:none;padding:0;margin:6px 0 0 0;">
        <li>🚲 <span style="color:{C.HUB_COLOR}"><b>Blue bike icons</b></span> = Proposed hubs</li>
        <li><span style="background:{C.BIKE_EXIST_COLOR};width:20px;height:3px;display:inline-block;vertical-align:middle;margin-right:6px;"></span>Existing bike lanes</li>
        <li><span style="background:{C.BIKE_PROP_COLOR};width:20px;height:3px;display:inline-block;vertical-align:middle;margin-right:6px;border-top:2px dashed {C.BIKE_PROP_COLOR};"></span>Proposed bike lanes</li>
        <li><span style="background:{C.HUB_COLOR};opacity:0.15;width:16px;height:16px;display:inline-block;border-radius:50%;margin-right:6px;border:1px solid {C.HUB_COLOR};"></span>{C.WALK_10MIN_M} m walkshed (~{walk_min} min walk)</li>
      </ul>
    </div>
    """
    m.get_root().html.add_child(folium.Element(legend_html))

    m.save(str(out_path))
    print(f"    → {out_path}")


# ---------------------------------------------------------------------------
# Map 3 — Isochrone AFTER hubs
# ---------------------------------------------------------------------------

def map_isochrone_after(
    stops:    gpd.GeoDataFrame,
    hubs:     gpd.GeoDataFrame,
    out_path: Path,
) -> None:
    print("  [map3] Building isochrone-after map …")
    m = _base_map()

    # Combine stops + hubs into one point set
    hubs_wgs = hubs.to_crs(C.WGS84)[["geometry"]].copy()
    stops_pts = stops[["geometry"]].copy()
    combined = pd.concat([stops_pts, hubs_wgs], ignore_index=True)
    combined_gdf = gpd.GeoDataFrame(combined, geometry="geometry", crs=C.WGS84)

    radii = [400, 800, 1200, 1600]
    rings = _isochrone_rings(combined_gdf, radii)
    _add_isochrone_rings(m, rings, "Walking time to nearest hub or MARTA stop")

    # Rail stations
    if "mode" in stops.columns:
        rail_mask3 = stops["mode"].astype(str).str.lower().isin(["rail", "subway", "metro"])
    else:
        rail_mask3 = stops.get("stop_name", pd.Series([""] * len(stops))).str.upper().str.contains(
            "STATION|RAIL", na=False
        )
    rail_fg = folium.FeatureGroup(name="Rail stations", show=True)
    for _, row in stops[rail_mask3].iterrows():
        folium.Marker(
            location=[row.geometry.y, row.geometry.x],
            icon=folium.Icon(color="black", icon="train", prefix="fa"),
            tooltip=row.get("stop_name", "Rail"),
        ).add_to(rail_fg)
    rail_fg.add_to(m)

    # Hubs
    hub_fg = folium.FeatureGroup(name="Proposed hubs", show=True)
    for _, row in hubs.iterrows():
        folium.Marker(
            location=[row.geometry.y, row.geometry.x],
            icon=folium.Icon(color="blue", icon="bicycle", prefix="fa"),
            tooltip=row.get("hub_id", "Hub"),
        ).add_to(hub_fg)
    hub_fg.add_to(m)

    folium.LayerControl(collapsed=False).add_to(m)
    _add_legend(m, rings, "Walking Time (After Hubs)")

    note_html = f"""
    <div style="position:fixed;top:10px;right:10px;z-index:1000;
         background:white;padding:10px 14px;border-radius:8px;
         box-shadow:0 2px 8px rgba(0,0,0,0.3);font-family:sans-serif;font-size:12px;max-width:240px;">
      <b>After Hub Deployment</b><br>
      {len(hubs):,} hubs + MARTA stops<br>
      Deep green = walkable in &lt;5 min<br>
      Red = &gt;20 min to nearest hub/stop
    </div>
    """
    m.get_root().html.add_child(folium.Element(note_html))

    m.save(str(out_path))
    print(f"    → {out_path}")


# ---------------------------------------------------------------------------
# Map 5 — Population density + income quartile filter
# ---------------------------------------------------------------------------

def map_population_density_income(
    tracts:   gpd.GeoDataFrame,
    hubs:     gpd.GeoDataFrame | None,
    stops:    gpd.GeoDataFrame | None,
    out_path: Path,
) -> None:
    """
    Interactive population-density choropleth with income-quartile filter layers.

    Logic mirrors value/scripts/07_make_maps.py::map_population_density and
    map_population_transit_reach — density = population_total / tract area (km²),
    coloured with a YlOrRd ramp. Toggle income groups via the layer control.
    """
    print("  [map5] Building population density + income filter map …")
    tracts = _prepare_tract_density(tracts)

    dens = tracts["pop_density_km2"].dropna()
    if dens.empty:
        print("  [map5] skip — no valid population density values")
        return

    vmin = float(dens.quantile(0.05))
    vmax = float(dens.quantile(0.95))

    m = _base_map()

    # Density layers — toggle via layer control (one income group at a time)
    _add_density_choropleth_layer(
        m, tracts,
        layer_name="Pop density — all tracts",
        show=True,
        vmin=vmin, vmax=vmax,
    )
    for q in C.INCOME_QUARTILE_ORDER:
        if q not in tracts["income_quartile"].astype(str).values:
            continue
        label = C.INCOME_QUARTILE_LABELS.get(q, q)
        n_tracts = (tracts["income_quartile"].astype(str) == q).sum()
        _add_density_choropleth_layer(
            m, tracts,
            layer_name=f"Pop density — {label} ({n_tracts} tracts)",
            show=False,
            vmin=vmin, vmax=vmax,
            income_filter=q,
        )

    # Proposed hubs
    if hubs is not None and not hubs.empty:
        hub_fg = folium.FeatureGroup(name="Proposed hubs", show=True)
        for _, row in hubs.iterrows():
            folium.CircleMarker(
                location=[row.geometry.y, row.geometry.x],
                radius=5,
                color=C.HUB_COLOR,
                fill=True,
                fill_color=C.HUB_COLOR,
                fill_opacity=0.85,
                weight=1,
                tooltip=row.get("hub_id", "Hub"),
            ).add_to(hub_fg)
        hub_fg.add_to(m)

    # Rail stations
    if stops is not None and not stops.empty:
        if "mode" in stops.columns:
            rail_mask = stops["mode"].astype(str).str.lower().isin(
                ["rail", "subway", "metro"]
            )
        else:
            rail_mask = stops.get("stop_name", pd.Series([""] * len(stops))).str.upper().str.contains(
                "STATION|RAIL", na=False
            )
        rail_fg = folium.FeatureGroup(name="Rail stations", show=True)
        for _, row in stops[rail_mask].iterrows():
            folium.Marker(
                location=[row.geometry.y, row.geometry.x],
                icon=folium.Icon(color="black", icon="train", prefix="fa"),
                tooltip=row.get("stop_name", "Rail station"),
            ).add_to(rail_fg)
        rail_fg.add_to(m)

    folium.LayerControl(collapsed=False).add_to(m)
    _add_density_legend(m, vmin, vmax)

    filter_note = "".join(
        f"<li>{C.INCOME_QUARTILE_LABELS.get(q, q)}</li>"
        for q in C.INCOME_QUARTILE_ORDER
        if q in tracts["income_quartile"].astype(str).values
    )
    note_html = f"""
    <div style="position:fixed;top:10px;right:10px;z-index:1000;
         background:white;padding:10px 14px;border-radius:8px;
         box-shadow:0 2px 8px rgba(0,0,0,0.3);font-family:sans-serif;font-size:12px;max-width:260px;">
      <b>Population Density Map</b><br>
      Census tract density (people/km²)<br><br>
      <b>Income filter</b> — use layer control (top-right):<br>
      <ul style="margin:4px 0 0 16px;padding:0;font-size:11px;">{filter_note}</ul>
      <small style="color:#666;">Toggle one density layer at a time.</small>
    </div>
    """
    m.get_root().html.add_child(folium.Element(note_html))

    m.save(str(out_path))
    print(f"    → {out_path}")


# ---------------------------------------------------------------------------
# Map 4 — Comparison dashboard
# ---------------------------------------------------------------------------

def map_comparison_dashboard(
    hubs:        gpd.GeoDataFrame,
    coverage_df: pd.DataFrame,
    out_path:    Path,
) -> None:
    print("  [map4] Building comparison dashboard …")

    row_10 = coverage_df[coverage_df["radius_m"] == 800].iloc[0]
    row_20 = coverage_df[coverage_df["radius_m"] == 1600].iloc[0]

    hub_near_bike = (hubs["bike_dist_m"] <= 300).sum() if "bike_dist_m" in hubs.columns else "N/A"
    hub_rail      = hubs["is_rail"].sum() if "is_rail" in hubs.columns else "N/A"
    hub_bus       = len(hubs) - int(hub_rail) if isinstance(hub_rail, (int, np.integer)) else "N/A"

    table_rows = ""
    for _, r in coverage_df.iterrows():
        table_rows += (
            f"<tr>"
            f"<td>{r['walk_threshold_min']} min ({r['radius_m']:.0f} m)</td>"
            f"<td>{r['coverage_before_pct']:.1f}%</td>"
            f"<td>{r['coverage_after_pct']:.1f}%</td>"
            f"<td style='color:{'green' if r['improvement_pp']>0 else 'black'};font-weight:bold'>"
            f"+{r['improvement_pp']:.1f} pp</td>"
            f"</tr>"
        )

    hub_rows = ""
    cols_show = ["hub_id", "stop_name", "stop_type", "bike_dist_m",
                 "dist_to_stop_m", "pop_within_800m"]
    cols_show = [c for c in cols_show if c in hubs.columns]
    for _, r in hubs.head(30).iterrows():
        cells = "".join(f"<td>{r.get(c, '')}</td>" for c in cols_show)
        hub_rows += f"<tr>{cells}</tr>"
    hub_headers = "".join(f"<th>{c.replace('_',' ').title()}</th>" for c in cols_show)

    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<title>Atlanta Hub Solution — Dashboard</title>
<style>
  body  {{ font-family: 'Segoe UI', Arial, sans-serif; background:#f5f5f5; margin:0; padding:20px; }}
  h1    {{ color:#1a1a2e; font-size:1.8rem; }}
  h2    {{ color:#16213e; font-size:1.2rem; border-bottom:2px solid #0571b0; padding-bottom:4px; }}
  .cards{{ display:flex; gap:16px; flex-wrap:wrap; margin-bottom:24px; }}
  .card {{ background:white; border-radius:10px; padding:16px 22px; flex:1 1 180px;
           box-shadow:0 2px 8px rgba(0,0,0,0.1); min-width:160px; }}
  .card .val {{ font-size:2.4rem; font-weight:700; color:#0571b0; }}
  .card .lbl {{ color:#555; font-size:0.85rem; }}
  table {{ border-collapse:collapse; width:100%; background:white;
           border-radius:8px; overflow:hidden; box-shadow:0 2px 6px rgba(0,0,0,0.08); }}
  th    {{ background:#0571b0; color:white; padding:10px 12px; text-align:left; font-size:0.85rem; }}
  td    {{ padding:8px 12px; font-size:0.83rem; border-bottom:1px solid #eee; }}
  tr:last-child td {{ border-bottom:none; }}
  tr:hover td {{ background:#f0f7ff; }}
  .section {{ background:white; border-radius:10px; padding:20px 24px; margin-bottom:20px;
              box-shadow:0 2px 8px rgba(0,0,0,0.08); }}
  .maps  {{ display:flex; gap:12px; flex-wrap:wrap; }}
  .map-link{{ background:#0571b0; color:white; text-decoration:none; padding:10px 18px;
              border-radius:6px; font-size:0.9rem; }}
  .map-link:hover {{ background:#0452a0; }}
  .pill {{ display:inline-block; background:#e8f4fd; color:#0571b0; border-radius:20px;
           padding:2px 10px; font-size:0.78rem; margin:2px; }}
</style>
</head>
<body>
<h1>🚲 Atlanta First/Last-Mile Hub Solution</h1>
<p style="color:#555;max-width:800px;">
  Proposed e-scooter / e-bike hubs placed at MARTA stops near bike lanes,
  using a greedy max-coverage algorithm to reach 95 % of Atlanta residents
  within a 10-minute walk.
</p>

<div class="cards">
  <div class="card">
    <div class="val">{len(hubs)}</div>
    <div class="lbl">Proposed hubs</div>
  </div>
  <div class="card">
    <div class="val" style="color:#1a9850;">{row_10['coverage_after_pct']:.0f}%</div>
    <div class="lbl">Pop within 10-min walk<br>(after hubs)</div>
  </div>
  <div class="card">
    <div class="val">{row_10['coverage_before_pct']:.0f}%</div>
    <div class="lbl">Pop within 10-min walk<br>(before hubs)</div>
  </div>
  <div class="card">
    <div class="val" style="color:#1a9850;">+{row_10['improvement_pp']:.0f}pp</div>
    <div class="lbl">Coverage improvement<br>(10-min walk)</div>
  </div>
  <div class="card">
    <div class="val">{int(hub_near_bike) if hub_near_bike != 'N/A' else '—'}</div>
    <div class="lbl">Hubs within 300 m<br>of a bike lane</div>
  </div>
  <div class="card">
    <div class="val">≥{C.MIN_SCOOTERS_PER_HUB}</div>
    <div class="lbl">Min scooters / bikes<br>per hub</div>
  </div>
</div>

<div class="section">
  <h2>🗺️ Interactive Maps</h2>
  <div class="maps">
    <a class="map-link" href="01_isochrone_before.html" target="_blank">
      📍 Before: Walking time to MARTA
    </a>
    <a class="map-link" href="02_hub_placement.html" target="_blank">
      🚲 Hub Placement + Bike Lanes
    </a>
    <a class="map-link" href="03_isochrone_after.html" target="_blank">
      ✅ After: Walking time to Hub/MARTA
    </a>
    <a class="map-link" href="05_population_density_income.html" target="_blank">
      🗺️ Population Density + Income Filter
    </a>
  </div>
</div>

<div class="section">
  <h2>📊 Coverage Comparison</h2>
  <table>
    <tr>
      <th>Walk threshold</th>
      <th>Before (MARTA only)</th>
      <th>After (Hubs + MARTA)</th>
      <th>Improvement</th>
    </tr>
    {table_rows}
  </table>
</div>

<div class="section">
  <h2>🗂️ Hub Design Principles</h2>
  <ul>
    <li><span class="pill">Bike proximity</span> Hubs placed ≤300 m from existing/proposed bike lanes where possible</li>
    <li><span class="pill">Transit link</span> Every hub sits at or adjacent to a MARTA bus or rail stop</li>
    <li><span class="pill">Capacity</span> Each hub accommodates ≥{C.MIN_SCOOTERS_PER_HUB} e-scooters or e-bikes</li>
    <li><span class="pill">Equity</span> Greedy algorithm prioritises low-income (Q1/Q2) tracts currently lacking scooter access</li>
    <li><span class="pill">10-min rule</span> 95 % of Atlanta residents within 800 m (10-min walk at 5 km/h) of a hub or MARTA stop</li>
    <li><span class="pill">Last-mile loop</span> Hub at bus stop → ride to home neighbourhood hub → walk ≤800 m home</li>
  </ul>
</div>

<div class="section">
  <h2>📋 Selected Hubs (first 30)</h2>
  <table>
    <tr>{hub_headers}</tr>
    {hub_rows}
  </table>
</div>

<div style="color:#888;font-size:0.75rem;margin-top:20px;">
  Generated from MARTA GTFS, ATLDOT bicycle infrastructure, US Census ACS 2022.<br>
  Hub placement is a planning tool; field validation required before deployment.
</div>
</body>
</html>"""

    out_path.write_text(html, encoding="utf-8")
    print(f"    → {out_path}")


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main() -> None:
    print("=" * 60)
    print("Map Builder — Atlanta Hub Solution")
    print("=" * 60)

    C.MAPS_DIR.mkdir(parents=True, exist_ok=True)
    C.TABLES_DIR.mkdir(parents=True, exist_ok=True)

    print("\n[1] Loading data …")
    stops = _load_required(C.MARTA_STOPS_FILE, "MARTA stops")
    hubs  = _load_required(C.HUB_SITES_FILE,   "Hub sites (run 01_place_hubs.py first)")

    bike_lanes = None
    if C.BIKE_LANES_FILE.exists():
        bike_lanes = gpd.read_file(C.BIKE_LANES_FILE)
        print(f"  Bike lanes: {len(bike_lanes):,} segments")
    else:
        print("  Bike lane file not found — hub map will omit bike layer")

    coverage_df = None
    if C.COVERAGE_FILE.exists():
        coverage_df = pd.read_csv(C.COVERAGE_FILE)
    else:
        print("  Coverage file not found — dashboard stats will be placeholder")
        coverage_df = pd.DataFrame({
            "walk_threshold_min": [5, 10, 15, 20],
            "radius_m":           [400, 800, 1200, 1600],
            "coverage_before_pct": [0, 0, 0, 0],
            "coverage_after_pct":  [0, 0, 0, 0],
            "improvement_pp":      [0, 0, 0, 0],
        })

    print("\n[2] Map 1 — Isochrone before hubs …")
    map_isochrone_before(stops, C.MAPS_DIR / "01_isochrone_before.html")

    print("\n[3] Map 2 — Hub placement …")
    map_hub_placement(stops, hubs, bike_lanes, C.MAPS_DIR / "02_hub_placement.html")

    print("\n[4] Map 3 — Isochrone after hubs …")
    map_isochrone_after(stops, hubs, C.MAPS_DIR / "03_isochrone_after.html")

    print("\n[5] Map 4 — Comparison dashboard …")
    map_comparison_dashboard(hubs, coverage_df, C.MAPS_DIR / "04_comparison_dashboard.html")

    tracts = None
    for f in (C.TRACT_GAPS_FILE, C.ATLANTA_TRACTS_FILE):
        if f.exists():
            tracts = gpd.read_file(f)
            print(f"\n[6] Map 5 — Population density + income filter …")
            print(f"  Tracts: {len(tracts):,} from {f.name}")
            map_population_density_income(
                tracts, hubs, stops,
                C.MAPS_DIR / "05_population_density_income.html",
            )
            break
    if tracts is None:
        print("\n[6] Map 5 — skipped (no tract data found)")

    print(f"\n{'=' * 60}")
    print("All maps saved to:", C.MAPS_DIR)
    print("  01_isochrone_before.html           — walking time to MARTA (current)")
    print("  02_hub_placement.html              — proposed hubs + bike lanes")
    print("  03_isochrone_after.html            — walking time after hub deployment")
    print("  04_comparison_dashboard.html       — summary dashboard")
    print("  05_population_density_income.html  — pop density + income filter")
    print("=" * 60)


if __name__ == "__main__":
    main()
