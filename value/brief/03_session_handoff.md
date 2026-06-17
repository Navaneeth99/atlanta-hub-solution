# Session Handoff Report — MARTA First/Last-Mile Analysis (`value/`)

**Purpose:** Context for continuing this project. Covers work done in the Jun 2026 chat session, validated findings, artifacts, gaps, and suggested next steps.

**Project scope:** Atlanta first/last-mile gap — MARTA rail, MARTA Reach, e-scooters (Bird/Lime), low-income access.

---

## 1. What This Chat Accomplished

### A. Accurate MARTA Reach zone boundaries

**Problem:** `marta_reach_zones.geojson` used hand-drawn rectangles. Reach overlays on maps were wrong.

**Solution:** Official boundaries are available via MARTA's trip planner backend, not as a public shapefile download.

| Item | Detail |
|------|--------|
| **Source** | OpenTripPlanner GraphQL: `https://tracker.itsmarta.com/otp/routers/default/index/graphql` |
| **Discovery** | `itsmarta.com/ride/planner` loads `ReachLayer-Csf1ziVs.js`, which queries `route(id) → stops → geometries.geoJson` |
| **Route IDs** | `MARTA:99301` … `MARTA:99312` (zones 301–312) |
| **Geometry** | One `MultiPolygon` per zone on a GTFS-Flex "stop area" |
| **Legacy URL** | `tracker.itsmarta.com/plan` redirects to `itsmarta.com/ride/planner` |

**Scripts updated/added:**

| File | Role |
|------|------|
| `value/scripts/00_build_zones.py` | Fetches all 12 zones from OTP; falls back to approximate boxes if API fails |
| `value/scripts/00_fetch_reach_zones_now.py` | Stdlib-only fetcher (no venv) for the same output |

**Output:** `value/data/processed/marta_reach_zones.geojson` now has official `MultiPolygon` geometries with `accuracy: "official"` and `provenance: "Official MARTA OTP GraphQL"`.

**Still approximate:** `value/data/processed/atldot_equity_zones.geojson` — no public ATLDOT GIS layer found.

---

### B. Two graph takeaways → validated findings

From map review, two conclusions were formalized and tied to pipeline metrics.

#### Finding 1 — Scooter density is low in low-income areas (except Midtown/Downtown)

**User observation:** Scooters are sparse in low-income tracts except the urban core.

**Data support:**

| Metric | Q1 (lowest income) | Notes |
|--------|-------------------|-------|
| Median distance to nearest scooter | 247 m | Skewed by Midtown/Downtown Q1 tracts |
| % tracts with **zero** scooters ≤400 m | **30.8%** | Peripheral Q1 deserts |
| % tracts scooter-reachable | 69.2% | Inflated by core |
| Scooter density (tract-level) | 5.97/km² | Q2/Q4 show 0.0 in aggregate table |

**Nuance:** Q1 averages look acceptable; **peripheral** low-income tracts (South/Southwest/West/East Atlanta) are underserved. Q2 is worse: **56.9%** zero-scooter tracts.

**Sources:** `outputs/tables/headline_metrics.csv`, `scooter_accessibility_by_income.csv`, `gap_summary_by_income.csv`

#### Finding 2 — MARTA Reach does not cover most low-income, population-dense areas

**User observation:** Reach zones miss dense low-income regions.

**Data support:**

| Metric | Value |
|--------|-------|
| % Q1 population inside a Reach zone | **30.8%** |
| % Q1 population **outside** Reach | **69.2%** |
| Q1 median walk to rail | **2,335 m** (vs Q4: 2,021 m) |

**Interpretation:** Reach targets low-ridership, low-density corridors. Dense, car-poor Q1 neighborhoods along the rail spine are largely outside Reach.

---

### C. Findings canvas (visual deliverable)

**File:** `canvases/marta-firstlastmile-findings.canvas.tsx` (Cursor workspace)

**Contents:**
- Two headline callouts (scooter desert + Reach gap)
- Bar charts: zero-scooter tracts by quartile, rail distance by quartile
- Donut: Q1 population inside vs outside Reach
- "Urban core effect" explanation
- Double-gap profile (peripheral low-income resident)
- Three recommended actions (R1–R3)

---

### D. Brief updated with validated results and Phase 2 recommendations

**File:** `brief/01_current_state_diagnostic.md`

**Changes:**
1. **Section 4** — Five uncertainties updated from `[REQUIRES DATA]` to **CONFIRMED** / pending with numbers.
2. **Section 5 (new)** — Strategic recommendations:
   - **R1:** Gap-indexed scooter corrals at rail stations bordering zero-scooter Q1 tracts (~8 stations cited, not yet exported as CSV)
   - **R2:** Station-feeder Reach sub-zones (West End, Lakewood/Ft McPherson, Vine City/Ashby, etc.)
   - **R3:** Fare integration — cap last-mile scooter at $1 for Breeze Card holders near stations
3. **Scope note** — Reach polygons now official via OTP; equity zones still approximate.

**Note:** Header still says "Phase 1: Diagnosis only" while Section 5 adds recommendations — worth updating in a follow-up edit.

---

## 2. Pipeline State (End of Chat)

### Data acquisition scripts (`value/scripts/`)

| Script | Function |
|--------|----------|
| `00_build_zones.py` / `00_fetch_reach_zones_now.py` | Reach + equity zones |
| `01_fetch_marta_gtfs.py` | Stops, rail/bus route lines |
| `02_fetch_census_acs.py` | Income, population, tract geometry |
| `03_fetch_scooter_gbfs.py` | GBFS snapshots, `last_moved`, disabled scooters |
| `04_fetch_bike_infrastructure.py` | ATLDOT bike lanes |
| `05_fetch_job_centers_lodes.py` | LEHD jobs |
| `06_analyze_gaps.py` | Gap metrics by income quartile |
| `07_make_maps.py` | Diagnostic maps |
| `08–11_*` | Parking impact module (separate track) |

### Key processed outputs

| File | Status |
|------|--------|
| `data/processed/marta_reach_zones.geojson` | **Official** OTP polygons (this chat) |
| `data/processed/marta_stops.geojson` | GTFS stops |
| `data/processed/marta_routes_rail.geojson` | Rail lines |
| `data/processed/scooters_latest.geojson` | Available scooters + movement metadata |
| `data/processed/scooters_disabled_latest.geojson` | Disabled vehicles |

### Maps produced by `07_make_maps.py`

| Map | Description |
|-----|-------------|
| `income_vs_rail_distance.png` | Income choropleth + rail stops |
| `population_density.png` | Population density |
| `scooter_transit_heatmap.png` | Scooter hexbin + rail + Q1 income mask (bottom quartile) |
| `reach_zones_vs_low_income.png` | Reach + equity vs Q1 tracts |
| `population_transit_reach.png` | Q1 pop density + rail + Reach (rerun after official zones) |
| `scooter_availability_status.png` | Active/stale/abandoned/disabled scooters |

**Action:** After updating Reach GeoJSON, rerun `07_make_maps.py` so Reach overlays use official boundaries.

### Headline metrics (current)

```
scooter_density_low_income          5.97
median_dist_nearest_scooter_Q1      247 m
pct_tracts_scooter_reachable_Q1     69.2%
median_dist_rail_Q1                 2335 m
pct_low_income_pop_in_reach_zone    30.8%
```

---

## 3. Analytical Logic Worth Preserving

### Income mask on maps
- Maps use **bottom income quartile (Q1)**, not median income.
- Q1 mask is **dissolved** (outer boundary only) on the scooter heatmap.
- Scooter layer is **in front**; borders thinned; **dpi=300**.

### Scooter "inaccessibility"
- `03_fetch_scooter_gbfs.py` tracks `last_reported`, `is_disabled`, `is_reserved`.
- **Movement inference:** cross-snapshot position change >20 m (`POSITION_NOISE_M`) → `hours_since_moved`.
- Map 5 prefers `hours_since_moved` over `hours_since_reported` for staleness.

### Reach zone fetch pattern (reusable)

```graphql
query($id: String!) {
  route(id: $id) {
    shortName longName color
    stops { gtfsId name geometries { geoJson } }
  }
}
```

POST to OTP URL with `id: "MARTA:99301"` … `"MARTA:99312"`. Extract stop where `geoJson.type` is `Polygon` or `MultiPolygon`.

---

## 4. Known Gaps & Limitations

| Gap | Impact | Suggested fix |
|-----|--------|---------------|
| **Shell unreliable in agent env** | Scripts not always run end-to-end in chat | User runs locally with `value/.venv` |
| **Maps may be stale** | Reach maps may predate official GeoJSON | Run `00_build_zones.py` then `07_make_maps.py` |
| **Single GBFS snapshot** | Scooter scarcity time-sensitive | Capture AM / PM / weekend windows in `03` |
| **Q1 aggregate masks geography** | 247 m median hides peripheral deserts | Add **central vs peripheral Q1** split in `06` |
| **~8 target stations (R1)** | Mentioned in brief, not exported | Spatial join: rail stops bordering zero-scooter Q1 tracts → CSV |
| **HIN / safety (uncertainty #4)** | Still pending | Overlay bike infra + HIN on Q1→station paths |
| **ATLDOT equity zones** | Still approximate rectangles | Monitor ATLDOT open data; manual trace if needed |
| **Brief header inconsistency** | Says Phase 1 only; Section 5 exists | Update title/status to Phase 2 |
| **Parking module** | Separate from first/last-mile story | See `brief/02_parking_impact.md` |

---

## 5. Recommended Next Steps (Priority Order)

1. **Refresh maps with official Reach boundaries**
   ```bash
   cd value
   .venv\Scripts\python.exe scripts\00_build_zones.py
   .venv\Scripts\python.exe scripts\07_make_maps.py
   ```

2. **Split Q1 into central vs peripheral** in `06_analyze_gaps.py`
   - Flag tracts within ~2 km of Downtown/Midtown centroid.
   - Report scooter metrics separately to support Finding 1.

3. **Export R1 station list**
   - Rail stops within X m of Q1 tracts where `pct_zero_scooters = 100%`.
   - Output: `outputs/tables/target_corral_stations.csv`.

4. **Multi-window GBFS sampling**
   - Run `03` at weekday AM, PM, weekend midday.
   - Aggregate min/median scooter counts per tract.

5. **Safety branch**
   - Protected-lane proximity + HIN overlap for Q1 tract centroids → nearest rail stop.

6. **Brief polish**
   - Update header to "Phase 1–2 complete".
   - Add map thumbnails or paths in Section 5.
   - Cross-link to findings canvas.

7. **Optional: GTFS-Flex in static feed**
   - Check if MARTA GTFS zip includes `locations.geojson` for Reach (alternative to OTP).

---

## 6. File Index for Future Sessions

```
value/
├── brief/
│   ├── 01_current_state_diagnostic.md   ← validated metrics + R1/R2/R3
│   ├── 02_parking_impact.md             ← separate parking stakeholder analysis
│   └── 03_session_handoff.md            ← this document
├── data/processed/
│   ├── marta_reach_zones.geojson        ← OFFICIAL (OTP) — updated this chat
│   └── atldot_equity_zones.geojson      ← approximate
├── outputs/tables/
│   ├── headline_metrics.csv
│   ├── gap_summary_by_income.csv
│   └── scooter_accessibility_by_income.csv
├── scripts/
│   ├── 00_build_zones.py                ← OTP fetch (primary)
│   ├── 00_fetch_reach_zones_now.py      ← stdlib fallback
│   ├── 06_analyze_gaps.py
│   └── 07_make_maps.py
canvases/
└── marta-firstlastmile-findings.canvas.tsx
```

---

## 7. One-Paragraph Summary for New Context

This chat fixed **wrong MARTA Reach boundaries** by sourcing official `MultiPolygon` zones from MARTA's OTP GraphQL API (`tracker.itsmarta.com`), updated `00_build_zones.py`, and saved accurate GeoJSON. It then turned two map observations into **validated findings**: (1) scooter supply in low-income Atlanta is concentrated in Midtown/Downtown while **30.8% of Q1 tracts have no scooter within 400 m**, and (2) only **30.8% of Q1 population** lives inside a Reach zone, so Reach does not cover dense low-income areas. These were documented in a **findings canvas**, **`headline_metrics.csv`**, and **Section 5 recommendations** (corral program, Reach station-feeders, fare integration). **Next:** rerun maps with official zones, split Q1 central vs peripheral, export target stations, and complete safety/HIN analysis.
