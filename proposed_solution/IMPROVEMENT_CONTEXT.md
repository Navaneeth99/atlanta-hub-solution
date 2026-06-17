# Hub Solution — Session Report & Improvement Context

**Date:** June 2026  
**Scope:** Work completed in the Cursor chat session building and refining `proposed_solution/` for Atlanta first/last-mile hub placement.  
**Purpose:** Handoff document for future development, debugging, and policy refinement.

---

## 1. Problem Statement (Original Ask)

Introduce **micromobility hubs** across Atlanta that:

1. Sit near existing or **proposed** bike infrastructure  
2. Are as close as possible to **MARTA bus/rail stops**  
3. Accommodate **≥ 3 e-scooters/bikes** per hub  
4. Serve **popular neighborhoods**  
5. Ensure **95% of residents** can reach a hub within a **10-minute walk**  
6. Enable **transit → hub → home** trips with minimal final walking  

**Deliverables requested:**

- Isochrone map: walking distance to nearest bus/metro **before** hubs  
- Bike path data (current + proposed)  
- Isochrone map **after** hub placement (nearest hub, bus, or metro)  
- New directory `proposed_solution/` reusing data from `value/`

---

## 2. Solution Architecture

```
proposed_solution/
├── run_pipeline.py              # Orchestrator (01 → 02)
├── run_pipeline.bat             # Windows shortcut
├── requirements.txt             # pandas, geopandas, folium, osmnx, …
├── IMPROVEMENT_CONTEXT.md       # This file
├── README.md                    # User-facing quick start (partially outdated — see §8)
├── scripts/
│   ├── config.py                # Paths, constants, ARC URLs, map styling
│   ├── 01_place_hubs.py         # Hub optimizer + bike fetch + coverage stats
│   ├── 02_build_maps.py         # Five interactive Folium HTML maps
│   └── walk_network.py          # OSM pedestrian network (OSMnx) — NEW
└── outputs/
    ├── hub_sites.geojson
    ├── maps/                    # 01–05 HTML maps + dashboard
    └── tables/
        ├── hub_summary.csv
        └── coverage_comparison.csv
```

**Upstream data (read-only from `value/data/processed/`):**

| File | Use |
|------|-----|
| `marta_stops.geojson` | Hub candidates, isochrone sources |
| `tract_gap_metrics.geojson` | Population grid, equity weighting, density map |
| `bike_lanes.geojson` | Cached bike layers (written by 01_place_hubs) |
| `atlanta_walk_network.graphml` | Cached OSM walk network (written by walk_network) |

---

## 3. Pipeline Steps

### Step 1 — `01_place_hubs.py`

| Stage | What it does |
|-------|----------------|
| Load MARTA stops + census tracts | From `value/` processed GeoJSON |
| Fetch bike lanes | ARC FeatureServer → OSM Overpass fallback → cache |
| Build population grid | 200 m spacing; Q1 tracts weighted **2×** for equity |
| Build candidates | Every MARTA stop + optional **bike-lane offset** points |
| Greedy max-coverage | Pick hubs until target coverage or `MAX_HUBS` |
| Enrich hubs | Nearest stop, income context, rationale string |
| Coverage comparison | Before/after stats at 400/800/1200/1600 m |
| Export | `hub_sites.geojson`, CSV tables |

### Step 2 — `02_build_maps.py`

| Map | File | Content |
|-----|------|---------|
| 1 | `01_isochrone_before.html` | Walk time to MARTA (before hubs) |
| 2 | `02_hub_placement.html` | Hubs + bike lanes + network walksheds |
| 3 | `03_isochrone_after.html` | Walk time to hub **or** MARTA (after) |
| 4 | `04_comparison_dashboard.html` | Summary cards + links |
| 5 | `05_population_density_income.html` | Pop density choropleth + income filter layers |

---

## 4. Key Algorithms & Design Choices

### 4.1 Greedy max-coverage

- **Candidates:** All MARTA stops (+ lane-offset points 10–200 m from stop on nearest bike facility)  
- **Objective:** Maximize newly covered **population-weighted** grid points within walk threshold  
- **Tie-break:** Rail stations preferred; then stops closer to bike lanes  
- **Stop condition:** `TARGET_COVERAGE` (95%) or `MAX_HUBS` (currently **400** in config)

### 4.2 Population grid

- Regular 200 m grid over census tracts  
- Each point inherits tract population / points-per-tract  
- **Equity:** `income_quartile` starting with `Q1` → weight × 2  

### 4.3 Walk distance model (major session upgrade)

**Before:** Euclidean radius (circle buffers) — not realistic on-the-ground walking.

**After:** OpenStreetMap **pedestrian network** via OSMnx:

- Graph cached at `value/data/processed/atlanta_walk_network.graphml` (~130k nodes, ~364k edges)  
- Shortest-path distances use edge `length` (metres)  
- **Hub placement & stats:** Dijkstra from snapped network nodes  
- **Maps:** Multi-source Dijkstra from all facilities; polygons built by buffering reachable **street edges** (city-wide) or **nodes** (per-hub walksheds)

Fallback to straight-line buffers if OSMnx unavailable.

### 4.4 Bike lane data source

**Primary (ARC Regional Active Transportation Inventory 2025):**

| Layer | URL endpoint | Status field |
|-------|--------------|--------------|
| Existing facilities | `Bike_Ped_Trails_Facilities_Oct_2025/FeatureServer/110` | `Existing` |
| Programmed/funded | `Programmed_Facilities_Oct_2025/FeatureServer/89` | `Programmed` |

Facility types: protected/unprotected bike lanes, greenways, sidepaths, park trails.

**Fallback:** OSM Overpass API (self-contained query in code).

**Removed:** ATLDOT `gis.atlantaga.gov` endpoint (503 errors).

### 4.5 Custom `_NNTree` class

Pure NumPy nearest-neighbour helper (no SciPy). Used for:

- Nearest MARTA stop to each hub  
- Straight-line fallback coverage  

**Memory fix:** Adaptive batch sizing (~16 MiB cap) in `query()`; chunked `query_ball_point()`.

**Bike distance fix:** Replaced vertex-based `_NNTree` on ~17k lane points with **`gpd.sjoin_nearest`** to line geometries (exact distance, no OOM).

---

## 5. Bugs Fixed in This Session

| Issue | Cause | Fix |
|-------|-------|-----|
| Bike fetch `OVERPASS_APP_NAME` error | `sys.path` pulled wrong `config` | Self-contained OSM query; removed `value/scripts` path injection |
| ATLDOT 503 | Service down | ARC FeatureServer as primary source |
| `ValueError: duplicate column names` on GeoJSON export | `rename(_name → stop_name)` when `stop_name` already existed | Direct column assignment in `build_candidates` |
| Coverage before/after identical (0 pp) | Hubs colocated on MARTA stops only | Added **bike-lane offset** candidates; dedupe combined facility points |
| Walk distance = radius circles | Buffer-based isochrones | `walk_network.py` + OSMnx street routing |
| `ArrayMemoryError` in `build_candidates` | `_NNTree.query(2000 × 16961 × 2)` | `sjoin_nearest` for bike distance; adaptive chunking |
| `enrich_hubs` extremely slow | Re-snapped full pop grid + Dijkstra **per hub** (~150×) | Reuse `pop_within_800m` from greedy step; `pop_coverage_batch()` with cached grid map |
| Map build Unicode error on Windows | `→` in print under cp1252 | Set `PYTHONIOENCODING=utf-8` or use ASCII in prints |

---

## 6. Current Output Snapshot (Latest Run)

### Coverage comparison (network walk distances)

| Walk threshold | Radius (m) | Before (MARTA only) | After (Hubs + MARTA) | Δ (pp) |
|----------------|------------|---------------------|----------------------|--------|
| ~5 min | 400 | 48.9% | 48.9% | 0.1 |
| ~10 min | 800 | 74.5% | 74.7% | 0.1 |
| ~15 min | 1200 | 85.3% | 85.3% | 0.0 |
| ~20 min | 1600 | 90.9% | 91.0% | 0.0 |

**Interpretation:**

- Network walk yields **lower** coverage than earlier crow-flies estimates (~83% → ~75% at 10 min) — more realistic.  
- Before/after improvement is still **tiny** because hubs are largely a **subset of existing MARTA stops** at the same locations; lane-offset hubs add only marginal new reach.  
- **95% target not met** at 10 min network walk with current candidate set and `MAX_HUBS=400`.

### Hub summary observations

- Mix of `candidate_type`: `stop` vs `bike_lane` (offset along facility)  
- Many hubs show `pop_within_800m = 0` — investigate grid ↔ network snapping or sparse grid weight assignment near those stops  
- Some hubs selected far from bike lanes (`bike_dist_m` > 1000 m) — greedy prioritizes coverage over bike proximity unless tie-broken

---

## 7. Configuration Reference (`config.py`)

| Parameter | Current value | Notes |
|-----------|---------------|-------|
| `TARGET_COVERAGE` | 0.95 | Not achieved with network walk |
| `MAX_HUBS` | 400 | Was 150 earlier in session |
| `WALK_10MIN_M` | 800 | @ 5 km/h |
| `GRID_SPACING_M` | 200 | |
| `BIKE_PROXIMITY_M` | 100 | Comment in file still says 300 — **stale comment** |
| `MIN_SCOOTERS_PER_HUB` | 3 | Annotation only |

---

## 8. Known Limitations & Open Issues

### 8.1 Coverage model

- Hubs at bus stops don't expand the transit access footprint much vs “all MARTA stops already exist.”  
- To show meaningful **hub value**, consider modeling **bike/scooter ride** from hub to home (not just walk to hub).  
- Or compare **before = rail only** vs **after = hubs + bus + rail**.

### 8.2 Performance

| Step | Bottleneck |
|------|------------|
| First run | OSM walk graph download (~2–3 min) |
| Greedy (network) | ~3k unique Dijkstra runs @ 800 m (~10–30 min) |
| Map isochrones | Edge-buffer union per radius band (~30–60 s each × 4) |
| `02_build_maps.py` full run | Several minutes; user aborted during test |

**Ideas:** Precompute and cache isochrone polygons; use node-only buffers for maps; reduce graph to largest connected component; simplify polygons before Folium export.

### 8.3 Data quality

- Walk network may not include all pedestrian paths, cut-throughs, or barriers.  
- Bike lane “programmed” layer = funded projects, not all conceptual plans.  
- Population grid points outside tracts get weight 0.  
- Duplicate MARTA stop entries (multiple platform points per station) inflate candidate count.

### 8.4 Documentation drift

- `README.md` still lists 4 maps (not 5), omits `walk_network.py`, osmnx dependency, and network-walk methodology.

### 8.5 Parameter tuning not yet explored

- Hard requirement: hub within `BIKE_PROXIMITY_M` of lane (currently used for offset candidates, not as filter)  
- Minimum `pop_within_800m` threshold per hub  
- Cap bus-stop hubs vs rail-first strategy  
- Equity constraint: minimum % of hubs in Q1 tracts

---

## 9. Recommended Next Improvements (Prioritized)

### High impact

1. **Decouple hub locations from stop coordinates** — generate candidates on street network nodes along bike corridors between stops and residential density peaks.  
2. **Two-mode accessibility** — walk to hub + short bike ride home (e.g. 1.5 km bike + 800 m walk).  
3. **Filter weak hubs** — drop hubs with `pop_within_800m = 0` or `bike_dist_m > 300 m`.  
4. **Deduplicate rail/bus stop candidates** — cluster stops within 50 m before greedy selection.

### Medium impact

5. **Cache isochrone GeoJSON** — avoid rebuilding edge unions on every map run.  
6. **Update README** — document network walk, map 5, osmnx install, runtime expectations.  
7. **Fix config comment/constant mismatch** — align `BIKE_PROXIMITY_M` comment with value.  
8. **Before baseline options** — rail-only or “no hub” scenario for clearer delta storytelling.

### Lower priority / polish

9. **Static PNG exports** — mirror `value/scripts/07_make_maps.py` population density figure.  
10. **Hub capacity optimization** — assign scooter counts by `pop_within_800m`.  
11. **Reach zone overlay** on hub map (`marta_reach_zones.geojson`).  
12. **CI / smoke test** — small bbox test graph to avoid 3-minute downloads in CI.

---

## 10. How to Run

```powershell
cd D:\gaTech\cox_comm_hackathon\proposed_solution

# Install deps (once)
..\.venv\Scripts\pip install -r requirements.txt

# Full pipeline
..\.venv\Scripts\python.exe run_pipeline.py

# Or step-by-step
..\.venv\Scripts\python.exe scripts\01_place_hubs.py
$env:PYTHONIOENCODING='utf-8'
..\.venv\Scripts\python.exe scripts\02_build_maps.py
```

**Prerequisites:** Run `value/scripts/01_fetch_marta_gtfs.py` and `value/scripts/06_analyze_gaps.py` first so `marta_stops.geojson` and `tract_gap_metrics.geojson` exist.

---

## 11. Key Functions Reference

| Function | File | Role |
|----------|------|------|
| `load_bike_lanes()` | 01 | ARC → OSM → cache |
| `build_population_grid()` | 01 | Weighted grid with equity multiplier |
| `build_candidates()` | 01 | Stops + lane-offset points; `sjoin_nearest` bike dist |
| `greedy_hub_selection()` | 01 | Max-coverage; sets `pop_within_800m` |
| `enrich_hubs()` | 01 | Metadata + rationale; reuses pop coverage |
| `compute_coverage_stats()` | 01 | Before/after table |
| `WalkNetwork.load()` | walk_network | Cache/load OSM graph |
| `WalkNetwork.isochrone_rings()` | walk_network | Network-based map rings |
| `map_population_density_income()` | 02 | Density + income quartile layers |

---

## 12. Session Timeline (Chronological)

1. Built initial `proposed_solution/` — greedy hubs, buffer isochrones, ATLDOT bike data  
2. Fixed bike fetch failures → OSM fallback → config import bugs  
3. Switched bike source to **ARC 2025** Experience Builder FeatureServices  
4. Fixed duplicate GeoJSON columns; added lane-offset candidates  
5. Added **population density + income filter** map (from `value/scripts/07_make_maps.py` logic)  
6. Replaced crow-flies walksheds with **OSMnx pedestrian network**  
7. Fixed memory blow-up in bike distance calculation  
8. Optimized **`enrich_hubs`** to reuse greedy coverage (major speedup)

---

## 13. Files Modified or Created in This Session

**Created:**

- `proposed_solution/` (entire tree)  
- `proposed_solution/scripts/walk_network.py`  
- `proposed_solution/IMPROVEMENT_CONTEXT.md`  
- `proposed_solution/outputs/maps/05_population_density_income.html`  
- `value/data/processed/atlanta_walk_network.graphml` (runtime cache)  
- `value/data/processed/bike_lanes.geojson` (runtime cache)

**Heavily modified:**

- `proposed_solution/scripts/01_place_hubs.py`  
- `proposed_solution/scripts/02_build_maps.py`  
- `proposed_solution/scripts/config.py`  
- `proposed_solution/requirements.txt`

---

*End of report. Use this document as the starting context for the next improvement iteration.*
