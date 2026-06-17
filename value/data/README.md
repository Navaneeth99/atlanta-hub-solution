# Data sources

All datasets are open and free. Scope is the **City of Atlanta** unless noted.
Run the scripts in `../scripts/` to (re)populate `raw/` and `processed/`.

| Dataset | Source | Script | License / notes |
|---|---|---|---|
| MARTA GTFS (stops, routes, schedules) | https://itsmarta.com/google_transit_feed/google_transit.zip | `01_fetch_marta_gtfs.py` | MARTA developer EULA; free, no key |
| MARTA Reach zones (12 on-demand zones) | https://itsmarta.com/reachmaps.aspx (traced) | hand-built `processed/marta_reach_zones.geojson` | Geometry approximated from official zone maps; see provenance note in the file |
| ATLDOT equity zones (3 micromobility zones) | https://www.atlantaga.gov/home/showdocument?id=62873 (traced) | hand-built `processed/atldot_equity_zones.geojson` | Approximated from Communities of Concern; provenance noted |
| Census ACS 5-year (income, vehicles, poverty) | https://api.census.gov/data/2022/acs/acs5 | `02_fetch_census_acs.py` | Public domain; **needs free Census API key** |
| Census TIGER tract geometry | https://tigerweb.geo.census.gov (ArcGIS REST) | `02_fetch_census_acs.py` | Public domain |
| E-scooter fleet locations (GBFS) | Bird & Lime Atlanta GBFS feeds | `03_fetch_scooter_gbfs.py` | Public GBFS; snapshots are point-in-time |
| ATLDOT bicycle routes (lanes, status) | https://gis.atlantaga.gov ArcGIS REST layer 30 | `04_fetch_bike_infrastructure.py` | City of Atlanta open data |
| LEHD LODES jobs (workplace area characteristics) | https://lehd.ces.census.gov/data/lodes/LODES8/ga | `05_fetch_job_centers_lodes.py` | Public domain |
| Parking context: parks, building footprints, multiuse trails (BeltLine) | https://gis.atlantaga.gov OpenDataService1 layers 26/10/32 | `08_fetch_parking_context.py` | City of Atlanta open data; host 503s/times out under load, so each layer is fetched independently and best-effort (optional) |
| Parking context: transit stops (for blocks-transit proxy) | LOCAL `marta_stops.geojson` (from MARTA GTFS, script 01) | `08_fetch_parking_context.py` | Reuses GTFS stops; no network call, avoids the flaky ATLDOT host |
| Scooter parking complaints | SeeClickFix API (ATL311 intake channel) https://seeclickfix.com/api/v2/issues | `09_fetch_parking_complaints.py` | Public API; **subset of all ATL311** — treat counts as a floor. Per 2019 city records, 311 = ~9% of enforcement actions; DPW street scans dominate |
| Parking enforcement scale (validated fallback) | City of Atlanta 90-Day SDMD Report (Apr 2019) https://citycouncil.atlantaga.gov/Home/ShowDocument?id=1720 | — (used in brief) | 6,808 enforcement actions in 6 months (4,330 impounds + 612 311 + 1,866 direct) |
| Improper-parking regulations & penalties | City Ord. 20-O-1174, ATLDOT Admin Regs, ATL311 KB | brief `02_parking_impact.md` | $1,000/offense; 2-hr response; impound at operator cost |
| Peer-city compliance benchmarks | PSU "Congested Sidewalks"; PBOT parking solutions | `config.COST_MODEL` | ~28% compliant / 76% fail >=1 / 12% severe |

## Refresh cadence

- **GTFS**: republished by MARTA periodically at the same URL. Re-run `01` to refresh.
- **GBFS**: real-time. The "can I find a scooter" claim depends on *when* you sample,
  so `03` writes timestamped snapshots. Capture at least three windows
  (weekday AM peak, weekday PM peak, weekend midday) before drawing conclusions.
- **ACS / LODES**: annual. Pinned vintages live in `../scripts/config.py`
  (`ACS_YEAR`, `LODES_YEAR`); bump them when newer data lands.
- **Parking context (`08`)**: infrequently updated city layers; re-run if the
  ATLDOT host (which 503s under load) is reachable. Optional — the cost model in
  `10` runs on literature rates if context is missing.
- **Complaints (`09`)**: ongoing. SeeClickFix is one ATL311 channel, so it
  undercounts; if it returns no scooter complaints, the brief falls back to
  ATLDOT **Dockless Annual Report** aggregate complaint counts.

## Improper-parking caveats (scripts 08–11)

- GBFS cannot measure the 5-ft sidewalk rule; `10` produces **proxy** violation
  flags (`in_park`, `on_building`, `on_beltline`, `blocks_transit`,
  `cluster_pileup`, `idle_abandoned`) calibrated against peer-city rates.
- `idle_abandoned` requires **>=2** timestamped GBFS snapshots.
- Cost-model outputs (`stakeholder_cost_model.csv`) are **transparent scenario
  ranges** from `config.COST_MODEL`, each parameter source-commented — not
  official figures.

## Directory layout

```
data/
├── raw/         # exactly what was downloaded (GTFS zip, GBFS json, LODES csv.gz, tracts)
└── processed/   # cleaned, clipped-to-Atlanta, analysis-ready layers + hand-built zones
```

## Provenance of hand-built zone files

MARTA Reach zone boundaries and ATLDOT equity zones are **not published as
downloadable GIS files** at the time of writing. The two GeoJSON files in
`processed/` are coarse polygon approximations digitized from the official
reference maps (links above), intended for overlay/relative analysis, not for
legal or precise area calculations. Each feature carries a `provenance` and
`accuracy` property documenting this. Replace with official GIS layers if/when
ATLDOT or MARTA publish them.
