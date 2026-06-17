"""
Pedestrian network walking distances via OpenStreetMap (OSMnx).

Replaces straight-line radius buffers with shortest-path distances along
walkable streets/sidewalks. The graph is downloaded once and cached to
value/data/processed/atlanta_walk_network.graphml.
"""

from __future__ import annotations

import sys
import time
from functools import lru_cache
from pathlib import Path
from typing import Optional

import geopandas as gpd
import networkx as nx
import numpy as np
import pandas as pd
from shapely.geometry import Point
from shapely.ops import unary_union

sys.path.insert(0, str(Path(__file__).resolve().parent))
import config as C

try:
    import osmnx as ox
    HAS_OSMNX = True
except ImportError:
    HAS_OSMNX = False


# ---------------------------------------------------------------------------
# Graph load / cache
# ---------------------------------------------------------------------------

def load_walk_graph(force_refresh: bool = False):
    """Load or download the Atlanta pedestrian network graph."""
    if not HAS_OSMNX:
        raise ImportError(
            "osmnx is required for network walking distances. "
            "Install with: pip install osmnx"
        )

    path = C.WALK_NETWORK_FILE
    if path.exists() and not force_refresh:
        print(f"  [walk] Loading cached network: {path.name}")
        return ox.load_graphml(path)

    west, south, east, north = C.ATLANTA_BBOX
    print(f"  [walk] Downloading OSM walk network for Atlanta bbox …")
    t0 = time.time()
    G = ox.graph_from_bbox(
        bbox=(west, south, east, north),
        network_type="walk",
        simplify=True,
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    ox.save_graphml(G, path)
    print(f"  [walk] Network saved: {len(G.nodes):,} nodes, "
          f"{len(G.edges):,} edges ({time.time() - t0:.0f}s)")
    return G


def _atlanta_boundary(crs: str = C.METRIC_CRS):
    """Return Atlanta tract union boundary in the given CRS."""
    for f in (C.TRACT_GAPS_FILE, C.ATLANTA_TRACTS_FILE):
        if f.exists():
            tracts = gpd.read_file(f).to_crs(crs)
            return unary_union(tracts.geometry)
    from shapely.geometry import box
    dummy = gpd.GeoDataFrame(
        geometry=gpd.points_from_xy(
            [C.ATLANTA_BBOX[0], C.ATLANTA_BBOX[2]],
            [C.ATLANTA_BBOX[1], C.ATLANTA_BBOX[3]],
        ),
        crs=C.WGS84,
    ).to_crs(crs)
    coords = [(g.x, g.y) for g in dummy.geometry]
    return box(coords[0][0], coords[0][1], coords[1][0], coords[1][1])


# ---------------------------------------------------------------------------
# Core network helpers
# ---------------------------------------------------------------------------

class WalkNetwork:
    """Cached pedestrian network for walk-distance queries."""

    def __init__(self, G):
        self.G = G
        self._node_coverage_cache: dict[tuple[int, float], np.ndarray] = {}
        self._node_to_grid: dict[int, list[int]] | None = None
        self._pop_weights: np.ndarray | None = None

    def bind_pop_grid(self, pop_grid: np.ndarray) -> None:
        """Cache grid→network-node mapping (expensive; call once per pop_grid)."""
        if (
            self._node_to_grid is not None
            and self._pop_weights is not None
            and len(self._pop_weights) == len(pop_grid)
        ):
            return
        _, self._node_to_grid = self._grid_node_map(pop_grid)
        self._pop_weights = pop_grid[:, 2]

    @classmethod
    def load(cls, force_refresh: bool = False) -> "WalkNetwork":
        return cls(load_walk_graph(force_refresh))

    def snap(self, gdf: gpd.GeoDataFrame) -> np.ndarray:
        """Map each point geometry to the nearest walk-network node id."""
        gdf_wgs = gdf.to_crs(C.WGS84)
        return ox.nearest_nodes(
            self.G, gdf_wgs.geometry.x.values, gdf_wgs.geometry.y.values
        )

    def walk_lengths(
        self,
        source_nodes: list[int] | np.ndarray,
        cutoff_m: Optional[float] = None,
    ) -> dict[int, float]:
        """Shortest network walk distance (metres) from any source node."""
        sources = list({int(n) for n in np.asarray(source_nodes).ravel()})
        if not sources:
            return {}
        return nx.multi_source_dijkstra_path_length(
            self.G, sources, cutoff=cutoff_m, weight="length"
        )

    def single_source_lengths(
        self, source_node: int, cutoff_m: float
    ) -> dict[int, float]:
        return nx.single_source_dijkstra_path_length(
            self.G, int(source_node), cutoff=cutoff_m, weight="length"
        )

    # ------------------------------------------------------------------
    # Isochrone polygons (maps)
    # ------------------------------------------------------------------

    def _polygon_from_reachable_nodes(
        self,
        lengths: dict[int, float],
        max_dist_m: float,
        clip_boundary,
        *,
        use_edges: bool = True,
    ):
        """Build a walk-shed polygon for all nodes with dist <= max_dist_m."""
        reach = {n for n, d in lengths.items() if d <= max_dist_m}
        if not reach:
            return None

        if use_edges and len(reach) > 500:
            sub = self.G.subgraph(reach)
            _, edges = ox.graph_to_gdfs(sub)
            if not edges.empty:
                edges_m = edges.to_crs(C.METRIC_CRS)
                poly = unary_union(
                    edges_m.geometry.buffer(C.NETWORK_EDGE_BUFFER_M, cap_style=2)
                )
                if clip_boundary is not None:
                    poly = poly.intersection(clip_boundary)
                if not poly.is_empty:
                    return gpd.GeoDataFrame(
                        geometry=[poly], crs=C.METRIC_CRS
                    ).to_crs(C.WGS84).geometry.iloc[0]

        pts = [
            Point(self.G.nodes[n]["x"], self.G.nodes[n]["y"])
            for n in reach
        ]
        gdf = gpd.GeoDataFrame(geometry=pts, crs=C.WGS84).to_crs(C.METRIC_CRS)
        poly = unary_union(gdf.geometry.buffer(C.NETWORK_NODE_BUFFER_M))
        if clip_boundary is not None:
            poly = poly.intersection(clip_boundary)
        if poly.is_empty:
            return None
        return gpd.GeoDataFrame(
            geometry=[poly], crs=C.METRIC_CRS
        ).to_crs(C.WGS84).geometry.iloc[0]

    def isochrone_rings(
        self,
        points_gdf: gpd.GeoDataFrame,
        radii_m: list[int],
    ) -> list[dict]:
        """
        Network-walk isochrone rings (not circular buffers).

        Returns the same structure as the old buffer-based _isochrone_rings:
            {"label": "0–5 min", "color": "#...", "geometry": shapely_polygon}
        """
        _nice = {400: 5, 800: 10, 1200: 15, 1600: 20}
        prev_min = 0
        labels = []
        for r in radii_m:
            t = _nice.get(r, round(r / C.WALK_SPEED_M_PER_MIN))
            labels.append(f"{prev_min}–{t} min")
            prev_min = t
        labels.append(f">{prev_min} min")

        colors = [
            "#1a9850", "#91cf60", "#fee08b", "#fc8d59", "#d73027",
        ]

        source_nodes = list(set(int(n) for n in self.snap(points_gdf)))
        max_r = max(radii_m)
        print(f"  [walk] Computing network isochrones from {len(source_nodes):,} "
              f"snapped nodes (max {max_r} m) …")
        t0 = time.time()
        lengths = self.walk_lengths(source_nodes, cutoff_m=max_r)
        print(f"  [walk] Reachable network nodes: {len(lengths):,} "
              f"({time.time() - t0:.1f}s)")

        boundary = _atlanta_boundary(C.METRIC_CRS)
        boundary_wgs = gpd.GeoDataFrame(
            geometry=[boundary], crs=C.METRIC_CRS
        ).to_crs(C.WGS84).geometry.iloc[0]

        cumulative = []
        for r in radii_m:
            t1 = time.time()
            poly_wgs = self._polygon_from_reachable_nodes(
                lengths, r, boundary, use_edges=True
            )
            print(f"    {r} m walkshed polygon ({time.time() - t1:.1f}s)")
            cumulative.append(poly_wgs)

        rings = []
        for i, (label, color) in enumerate(zip(labels, colors)):
            if i == 0:
                ring = cumulative[0]
            elif i < len(radii_m):
                if cumulative[i] is None or cumulative[i - 1] is None:
                    continue
                ring = cumulative[i].difference(cumulative[i - 1])
            else:
                if cumulative[-1] is None:
                    continue
                ring = boundary_wgs.difference(cumulative[-1])

            if ring is None or ring.is_empty:
                continue
            rings.append({"label": label, "color": color, "geometry": ring})
        return rings

    def walkshed_polygon(
        self,
        point,
        radius_m: float,
        *,
        use_edges: bool = False,
    ):
        """Network walkshed polygon for a single facility point."""
        node = int(self.snap(
            gpd.GeoDataFrame(geometry=[point], crs=C.WGS84)
        )[0])
        lengths = self.single_source_lengths(node, radius_m)
        return self._polygon_from_reachable_nodes(
            lengths, radius_m, clip_boundary=None, use_edges=use_edges
        )

    # ------------------------------------------------------------------
    # Population coverage (hub placement + stats)
    # ------------------------------------------------------------------

    def _grid_node_map(self, pop_grid: np.ndarray) -> tuple[np.ndarray, dict[int, list[int]]]:
        """Snap population grid to network nodes; return node ids + node→grid indices."""
        grid_gdf = gpd.GeoDataFrame(
            geometry=gpd.points_from_xy(pop_grid[:, 0], pop_grid[:, 1]),
            crs=C.METRIC_CRS,
        ).to_crs(C.WGS84)
        grid_nodes = self.snap(grid_gdf)
        node_to_grid: dict[int, list[int]] = {}
        for i, n in enumerate(grid_nodes):
            node_to_grid.setdefault(int(n), []).append(i)
        return grid_nodes, node_to_grid

    def grid_indices_within_walk(
        self,
        source_node: int,
        radius_m: float,
        node_to_grid: dict[int, list[int]],
    ) -> np.ndarray:
        """Grid point indices reachable within radius_m network walk of source_node."""
        key = (int(source_node), float(radius_m))
        if key in self._node_coverage_cache:
            return self._node_coverage_cache[key]

        lengths = self.single_source_lengths(source_node, radius_m)
        covered: list[int] = []
        for n in lengths:
            covered.extend(node_to_grid.get(int(n), []))
        arr = np.asarray(covered, dtype=int)
        self._node_coverage_cache[key] = arr
        return arr

    def coverage_sets_for_candidates(
        self,
        candidates: gpd.GeoDataFrame,
        pop_grid: np.ndarray,
        radius_m: float,
    ) -> list[np.ndarray]:
        """For each candidate, grid indices within network walk distance."""
        self.bind_pop_grid(pop_grid)
        node_to_grid = self._node_to_grid
        assert node_to_grid is not None
        cand_nodes = self.snap(candidates)

        # Deduplicate dijkstra by source node, then map back to candidates
        unique_nodes = list(set(int(n) for n in cand_nodes))
        print(f"  [walk] Pre-computing network coverage for "
              f"{len(unique_nodes):,} unique nodes …")
        t0 = time.time()
        node_sets: dict[int, np.ndarray] = {}
        for i, n in enumerate(unique_nodes):
            node_sets[n] = self.grid_indices_within_walk(n, radius_m, node_to_grid)
            if (i + 1) % 500 == 0:
                print(f"    … {i + 1:,}/{len(unique_nodes):,} nodes "
                      f"({time.time() - t0:.0f}s)")
        print(f"  [walk] Network coverage pre-compute done ({time.time() - t0:.0f}s)")

        return [node_sets[int(n)] for n in cand_nodes]

    def population_coverage(
        self,
        facilities: gpd.GeoDataFrame,
        pop_grid: np.ndarray,
        radius_m: float,
    ) -> float:
        """Population-weighted fraction within network walk distance."""
        total = pop_grid[:, 2].sum()
        if total <= 0:
            return 0.0

        self.bind_pop_grid(pop_grid)
        node_to_grid = self._node_to_grid
        pop_weights = self._pop_weights
        assert node_to_grid is not None and pop_weights is not None
        source_nodes = list(set(int(n) for n in self.snap(facilities)))
        lengths = self.walk_lengths(source_nodes, cutoff_m=radius_m)

        covered_weight = 0.0
        seen: set[int] = set()
        for n in lengths:
            for gi in node_to_grid.get(int(n), []):
                if gi not in seen:
                    seen.add(gi)
                    covered_weight += pop_weights[gi]
        return covered_weight / total

    def pop_coverage_batch(
        self,
        points_gdf: gpd.GeoDataFrame,
        pop_grid: np.ndarray,
        radius_m: float,
    ) -> list[int]:
        """
        Population count within network walk of each point.
        Reuses cached grid mapping and per-node dijkstra results.
        """
        self.bind_pop_grid(pop_grid)
        node_to_grid = self._node_to_grid
        pop_weights = self._pop_weights
        assert node_to_grid is not None and pop_weights is not None

        hub_nodes = self.snap(points_gdf.to_crs(C.WGS84))
        node_pop: dict[int, int] = {}
        for n in set(int(x) for x in hub_nodes):
            idxs = self.grid_indices_within_walk(n, radius_m, node_to_grid)
            node_pop[n] = int(pop_weights[idxs].sum()) if len(idxs) else 0
        return [node_pop[int(n)] for n in hub_nodes]

    def pop_weight_within_walk(
        self,
        point,
        pop_grid: np.ndarray,
        radius_m: float,
    ) -> int:
        """Population weight within network walk of a single point."""
        gdf = gpd.GeoDataFrame(geometry=[point], crs=C.WGS84)
        return self.pop_coverage_batch(gdf, pop_grid, radius_m)[0]


def try_load_walk_network() -> Optional[WalkNetwork]:
    """Load walk network if osmnx is available; return None on failure."""
    if not HAS_OSMNX:
        print("  [walk] osmnx not installed — falling back to straight-line distance")
        return None
    try:
        return WalkNetwork.load()
    except Exception as exc:
        print(f"  [walk] Network load failed ({exc}) — falling back to straight-line")
        return None
