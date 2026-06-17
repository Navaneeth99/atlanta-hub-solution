# Atlanta First/Last-Mile Hub Solution

## Overview

This solution proposes a network of **e-scooter/e-bike hubs** across Atlanta to
close the first/last-mile gap identified in the [current-state diagnostic](../value/brief/01_current_state_diagnostic.md).

### The Problem

- MARTA's rail + bus network is spine-shaped; **69.2 % of low-income residents
  are outside MARTA Reach zones**.
- E-scooters cluster in affluent areas; **30.8 % of Q1 tracts have zero scooters
  within 400 m**.
- Improper parking (76 % non-compliance) turns a mobility asset into a barrier.

### The Solution: Hubs

Hubs are **designated corral stations** placed at:

1. **MARTA bus/rail stops** — enabling a seamless transit ↔ micromobility link.
2. **Near bike lanes** — so riders have a safe, protected route to ride on.
3. **In residential neighbourhoods** — so residents can walk ≤10 min to a hub,
   ride to a transit stop, and reverse the trip home.
4. **Capacity ≥ 3 scooters/bikes** — always available, no hunting required.

### Hub Placement Algorithm

1. **Candidate generation** — every MARTA stop is a candidate hub location.
2. **Scoring** — candidates ranked by proximity to bike lanes (closer = better)
   and whether they serve a rail station (higher priority).
3. **Greedy max-coverage** — select hubs one at a time, each time choosing the
   stop that covers the most uncovered population within an 800 m (≈ 10 min)
   walking radius, until **95 % of Atlanta's population** is within 10 min of
   either a hub or a MARTA stop.

---

## Directory Structure

```
proposed_solution/
├── README.md
├── run_pipeline.py          # Run this to generate all outputs
├── scripts/
│   ├── config.py            # Paths and constants
│   ├── 01_place_hubs.py     # Hub placement optimizer
│   └── 02_build_maps.py     # Interactive HTML maps
└── outputs/
    ├── hub_sites.geojson    # Proposed hub locations (GeoJSON)
    ├── maps/
    │   ├── 01_isochrone_before.html    ← open in browser
    │   ├── 02_hub_placement.html       ← open in browser
    │   ├── 03_isochrone_after.html     ← open in browser
    │   └── 04_comparison_dashboard.html← open in browser
    └── tables/
        ├── hub_summary.csv
        └── coverage_comparison.csv
```

---

## Quick Start

```bash
# From repo root — uses the existing value/.venv automatically
python proposed_solution/run_pipeline.py
```

Or run steps individually:

```bash
cd proposed_solution
python scripts/01_place_hubs.py   # hub placement + bike lane fetch
python scripts/02_build_maps.py   # generate HTML maps
```

---

## Output Maps

| Map | Description |
|-----|-------------|
| `01_isochrone_before.html` | Walking-time rings to nearest MARTA stop (current state). Green = <5 min, red = >20 min. |
| `02_hub_placement.html` | Proposed hub locations overlaid on bike lanes and transit stops, with 800 m walksheds. |
| `03_isochrone_after.html` | Same isochrone view but using hubs + MARTA stops combined — shows coverage gain. |
| `04_comparison_dashboard.html` | Summary card with before/after coverage statistics and link to all maps. |

---

## Key Parameters

| Parameter | Value | Rationale |
|-----------|-------|-----------|
| Walk threshold | 800 m (10 min) | 5 km/h walking speed; 95th percentile accessibility target |
| Coverage target | 95 % of population | Policy requirement from diagnostic brief |
| Bike lane proximity | ≤ 300 m preferred | Safe riding corridors for scooter/bike trips |
| Min scooters per hub | 3 | Ensures availability; matches R1 recommendation |
| Hub cap | 150 | Budget/feasibility ceiling |

---

## Data Sources

All data reused from the `value/` pipeline (no re-fetching needed except bike lanes):

| File | Source |
|------|--------|
| `value/data/processed/marta_stops.geojson` | MARTA GTFS |
| `value/data/processed/atlanta_tracts.geojson` | US Census TIGERweb |
| `value/data/processed/tract_gap_metrics.geojson` | Pipeline script 06 |
| `value/data/processed/bike_lanes.geojson` | ATLDOT ArcGIS (auto-fetched; OSM fallback) |

---

## Improvements Over Baseline

Beyond the three hub-placement maps, the pipeline includes:

- **Equity weighting** — greedy algorithm prioritises Q1/Q2 income tracts
  currently in scooter deserts (30.8 % zero-scooter tracts).
- **Rail-station priority** — MARTA rail stations are always included as hubs
  since they are highest-traffic transfer points.
- **Bike-path proximity scoring** — hubs near protected lanes reduce the safety
  barrier identified in the diagnostic (HIN overlap).
- **Population coverage statistics** — quantifies improvement at 5, 10, 15, 20
  min walking thresholds for accountability.
