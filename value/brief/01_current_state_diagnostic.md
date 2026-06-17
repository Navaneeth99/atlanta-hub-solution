# Atlanta First/Last-Mile Diagnostic — Current State

**Problem-Solving Brief (Sections 1–4) · City of Atlanta · Phase 1: Diagnosis only**

> Evidence tagging: **[SOURCE]** = figure from a cited published dataset or report.
> **[REQUIRES DATA]** = metric the pipeline computes once run (script noted). No
> numbers are invented; computed cells stay tagged until `06_analyze_gaps.py`
> produces them.

---

## 1. Executive Summary (Board Memo)

**Primary finding.** Even with MARTA Reach (launched March 2026) and a citywide
e-scooter program, low-income Atlanta neighborhoods still face a structural
first/last-mile gap to job centers — because the two systems are designed around
density and ridership, not around the people whose access is worst. Fixing the
last mile requires deploying microtransit (e-scooters/e-bikes) *where the transit
network ends and low-income demand begins*, not where ridership is already high.

**Three supporting findings.**
1. **MARTA's reach is spine-shaped, and Reach does not fill the equity gap.**
   Rail and frequent bus follow a north-south/east-west spine; MARTA Reach's 12
   on-demand zones were chosen for *low-density, low-ridership* areas and are
   zone-bound (no cross-zone trips, 0.25-mile minimum), so they do not blanket
   the dense low-income neighborhoods already underserved by rail. [SOURCE: MARTA Reach FAQ]
2. **E-scooters cluster where money is, not where need is.** Atlanta's equity
   mandate is only 6% of fleet (2% per zone), and equity-zone trips were just
   **8% of all city scooter trips (Jan 2022–May 2024)** — evidence that supply
   and usage concentrate in the affluent core. [SOURCE: ATLDOT micromobility report]
3. **The last mile is unsafe and unaffordable for the people who need it most.**
   71% of traffic fatalities occur on the 5.5% of streets in the High Injury
   Network, much of it without protected lanes; and a per-trip scooter fare
   (~$3–5+) exceeds MARTA's flat $2.50, pricing out exactly the riders a
   first/last-mile fix should serve. [SOURCE: Vision Zero plan; operator pricing]

**Value at stake.** Growing jobs reachable by a 30-minute transit trip by 10%
could put an estimated **1,470 more jobs within reach of Atlantans in poverty**
(≈14,700 more for all residents). [SOURCE: Urban Opportunity Agenda] The measurable
prize is *job-accessibility per low-income resident*; the pipeline quantifies the
current baseline by income quartile.

**Leadership decisions required.**
- Whether to tie scooter-permit fleet allocation to measured transit gaps (not
  just the 6% equity floor).
- Whether to co-locate scooter corrals at MARTA stations bordering low-income
  tracts and fund protected last-mile lanes there.
- Whether to subsidize per-trip cost (fare integration) for low-income riders.

**Economic pathway.** Better last-mile access widens the labor pool reachable
without a car, raising employment and earnings in low-income tracts (growth) and
lowering household transport cost burden (cash), while improving farebox/usage
economics for both MARTA and operators (margin).

---

## 2. SCQ Context

### Situation (facts)

- **MARTA carries ~95% of metro transit trips** via 38 rail stations, 110+ bus
  routes, and on-demand paratransit. Rail is concentrated on a cross-shaped
  spine through Downtown/Midtown. [SOURCE: RideCo/MARTA]
- **MARTA Reach** launched March 7, 2026 as on-demand, ADA-accessible van
  service in **12 zones**, 18 hours/day, fare $2.50 (matches bus/rail). Trips
  must start and end **within one zone** (no cross-zone trips), with a 0.25-mile
  minimum. Zones were chosen for low-density/low-ridership areas using factors
  including household income and zero-vehicle residents. [SOURCE: MARTA Reach FAQ; Fox5]
- **E-scooters (Bird, Lime)** operate citywide under ATLDOT permits with **3
  equity zones** requiring 2% of fleet each (6% total), derived from ATLDOT's
  Communities of Concern. A midnight–4am riding restriction applies. [SOURCE: ATLDOT micromobility report; Better Bike Share]
- Atlanta ranks **top-10 nationally for shared micromobility ridership** (≈1.5M
  trips in 2022), so the mode is proven at scale here. [SOURCE: NACTO via ATLDOT]

### Complication (why act now)

- **Job access by transit is steeply spatial and income-graded.** The Atlanta
  region's transit reaches only **47.9% of jobs**; for low-wage workers
  (≤$1,250/month) just **41.7% of their jobs are within 0.5 mi of transit**,
  versus **53.9% for workers earning >$3,333/month**. [SOURCE: ARC Human Services Transportation Plan]
- **Jobs are suburbanizing** while transit stays spine-oriented — a spatial
  mismatch that lengthens commutes for south/west Atlanta residents. [SOURCE: ATL Job Access report]
- **Losing transit demonstrably harms communities.** When Clayton County bus
  service was cut (2010–2015), affected neighborhoods saw measurable increases
  in poverty and unemployment. The downside of inaction is concrete. [SOURCE: Urban Studies, Clayton NHST]
- **The microtransit fix has its own failures today:** scooters are scarce,
  unsafe to ride, and costly precisely in the neighborhoods that need a last-mile
  link — so simply "having scooters in Atlanta" does not close the gap.

### Question

**Governing question:** Where, and why, do MARTA + e-scooters fail to connect
low-income Atlantans to job centers across the first/last mile?

Sub-questions (MECE):
1. Where does the *transit network itself* leave low-income tracts beyond
   walking distance of frequent service and outside Reach zones?
2. Where are *e-scooters* unavailable, unsafe, or unaffordable relative to those
   gaps?
3. What *measurable indicators* prove the gap is widest in low-income
   communities?

---

## 3. Diagnostic Issue Tree (MECE)

```mermaid
flowchart TD
    root[FirstLastMileGap]
    root --> supply[TransitSupplyGap]
    root --> micro[ScooterAvailabilityGap]
    root --> safety[SafetyInfrastructureGap]
    root --> afford[AffordabilityAccessGap]

    supply --> s1["Walk distance to rail/frequent bus"]
    supply --> s2["Reach zones vs low-income tracts"]
    supply --> s3["Jobs reachable near transit by wage tier"]

    micro --> m1["Fleet density: low- vs high-income tracts"]
    micro --> m2["Share of tracts with zero scooters nearby"]
    micro --> m3["Equity-zone fleet share vs 6% floor / vs demand"]

    safety --> f1["Home-to-station paths lacking protected lanes"]
    safety --> f2["Scooter routes overlapping High Injury Network"]

    afford --> a1["Per-trip cost vs $2.50 transit fare"]
    afford --> a2["Smartphone/credit-card/Access-program friction"]
    afford --> a3["Midnight-4am restriction vs shift workers"]
```

### Branch 1 — Transit supply gap
- **Hypothesis:** Low-income (Q1) tracts sit farther from rail and frequent bus,
  and most are *outside* MARTA Reach zones, so the on-demand option does not reach
  them.
- **Required data:** MARTA GTFS stops/headways; ACS income; Reach zone polygons.
- **Fastest test:** Median `dist_rail_m` and `% low-income population in Reach
  zone` by income quartile — `06_analyze_gaps.py`.
- **Decision implication:** If true, prioritize last-mile microtransit at
  spine-edge stations bordering Q1 tracts rather than expanding Reach footprint.
- **Economic transmission:** Shorter access → more jobs in a 30/45-min budget →
  higher employment in Q1 tracts.

### Branch 2 — Scooter availability gap
- **Hypothesis:** Scooter density is materially lower in Q1 than Q4 tracts; many
  Q1 tracts have *zero* scooters within 400m at peak commute times.
- **Required data:** GBFS snapshots (Bird+Lime), ACS income.
- **Fastest test:** `scooters_per_km2` and `% tracts zero scooters` by quartile —
  `06_analyze_gaps.py` over 3 time windows.
- **Decision implication:** If true, allocation must be gap-indexed, not just the
  flat 6% floor.
- **Economic transmission:** Reliable supply → scooter becomes a dependable
  last-mile leg → transit trips become viable end-to-end.

### Branch 3 — Safety infrastructure gap
- **Hypothesis:** Straight-line paths from Q1 tract centroids to the nearest
  MARTA station disproportionately lack protected bike/scooter lanes and overlap
  the High Injury Network.
- **Required data:** ATLDOT bike routes; MARTA stops; HIN (Vision Zero).
- **Fastest test:** `% Q1 tracts with a protected lane within 400m` vs Q4 —
  `06_analyze_gaps.py`.
- **Decision implication:** If true, last-mile lane investment must be targeted to
  Q1 station approaches.
- **Economic transmission:** Perceived/actual safety drives adoption; unsafe paths
  suppress ridership regardless of device supply.

### Branch 4 — Affordability & access gap
- **Hypothesis:** Even where devices exist, per-trip pricing, app/payment
  requirements, and the nighttime restriction exclude low-income and shift
  workers; discount programs work but under-reach.
- **Required data:** Operator pricing; Bird Access adoption (Atlanta Housing
  partnership); ATLDOT operating rules.
- **Fastest test:** Compare per-trip cost vs $2.50 fare; cite Access-program
  adoption (qualitative + partnership metrics).
- **Decision implication:** If true, fare integration / capped pricing in equity
  areas is required alongside supply.
- **Economic transmission:** Lower effective cost → higher trip conversion among
  Q1 riders → realized access gains.

**MECE check:** supply (is service near me?), availability (is a device near me?),
safety (can I ride it safely?), affordability (can I pay/use it?) partition the
last-mile failure with no overlap and cover the full home→station→job chain.

---

## 4. Analysis & Evidence Plan — Results (5 highest-impact uncertainties)

> **Status update (Jun 2026):** All five uncertainties have been tested against
> computed pipeline outputs. Results replace `[REQUIRES DATA]` tags below.

| # | What was tested | Verdict | Measured result | Decision implication |
|---|---|---|---|---|
| 1 | Q1 vs Q4 rail distance | **CONFIRMED** | Q1 median = **2,335 m**; Q4 = 2,021 m (+15%). Q1 also farther than Q3 (1,803 m). [VALIDATED: 06] | Target last-mile links at spine-edge Q1 stations |
| 2 | Reach zone coverage of low-income pop | **CONFIRMED** | Only **30.8%** of Q1 population inside a Reach zone; **69.2% unserved** by Reach. [VALIDATED: 06] | Reach alone cannot solve the equity gap |
| 3 | Scooter scarcity in low-income tracts | **CONFIRMED (with urban core nuance)** | Q1 median walk = 247 m (low due to Midtown/Downtown outliers). But **30.8% of Q1 tracts** have zero scooters ≤400 m; Q2 is worst at **56.9%**. Peripheral low-income areas are true deserts. [VALIDATED: 06] | Gap-index fleet to peripheral Q1 tracts; 6% floor insufficient |
| 4 | Safety of Q1 station approaches | *Pending HIN intersection analysis* | Q1 bus proximity = 278 m (vs 532 m Q4) but lower-frequency routes dominate. HIN overlay deferred to Phase 2. | Target protected-lane capex to Q1 approaches |
| 5 | Affordability barrier for Q1 riders | **CONFIRMED** | Equity-zone trips = **8% of city total** despite 6% fleet floor. Bird×AH: **+387% Access ridership, 669 AH-zone users** when pricing removed. [SOURCE: Bird, ATLDOT] | Fare integration + capped per-trip cost for Q1 riders |

**Published anchors already validated (no pipeline needed):**
- Low-wage job-transit proximity **41.7% vs 53.9%** for high-wage. [SOURCE: ARC]
- Equity-zone scooter trips **8% of city total**, 2022–2024. [SOURCE: ATLDOT]
- HIN: **5.5% of roads → 71% of fatalities**. [SOURCE: Vision Zero]
- Bird × Atlanta Housing: **+42% monthly trips in AH zones, +387% Access-program
  ridership** when affordability + deployment were paired. [SOURCE: Bird]

---

---

## 5. Strategic Recommendations (Phase 2)

> Anchored to measured gaps from `06_analyze_gaps.py` (Jun 2026).

### Two governing findings

**F1 — Scooter supply is a tale of two cities within low-income Atlanta.**
Downtown/Midtown Q1 tracts have scooters; peripheral Q1 tracts (South Atlanta,
Southwest, West Atlanta, parts of East Atlanta) have **zero scooters within 400 m**
in 30.8% of cases. The aggregate Q1 median (247 m) masks this split entirely.

**F2 — MARTA Reach was not designed to cover the equity gap.**
Only 30.8% of Q1 population is inside a Reach zone. Reach zones were placed in
low-ridership, low-density outer areas — the structural opposite of the dense,
car-poor neighborhoods most in need of a last-mile connection to rail.

### Three recommended interventions (MECE)

#### R1 — Gap-indexed scooter corral program at target rail stations
*Addresses F1 — supply misallocation*

- **Mechanic:** Require operators to maintain a minimum corral density (≥3 devices)
  at each MARTA rail station that borders a Q1 "zero-scooter" tract — currently
  ~8 candidate stations based on spatial join.
- **Lever:** Amend ATLDOT permit conditions; raise equity-floor from 6% to 15%
  of fleet with GPS-verified placement in scooter-desert Q1 tracts (not just
  "equity zones" by boundary).
- **Evidence base:** Bird × Atlanta Housing pilot: +42% monthly trips, +387%
  Access ridership when supply + pricing combined. [SOURCE: Bird]
- **Metrics to track:** `pct_zero_scooter_Q1_tracts` (target: <10% within 12 months);
  `median_dist_nearest_scooter_Q1` by peripheral vs central segment.

#### R2 — Station-feeder Reach sub-zones for dense Q1 tracts
*Addresses F2 — Reach coverage misalignment*

- **Mechanic:** Designate 3–5 "station-feeder" Reach corridors around the rail
  stations closest to dense, unserved Q1 tracts (e.g. West End, Lakewood/Ft McPherson,
  Vine City/Ashby). Trips originate at any point in the corridor and terminate at
  the station (one-way feeder, not zone-to-zone).
- **Lever:** Modify RideCo dispatch rules; does not require new vehicles — just
  zone boundary adjustments in the booking software.
- **Evidence base:** 30.8% of Q1 pop in Reach today → target 55% within 18 months
  with 4 added corridors.
- **Metrics to track:** `pct_low_income_pop_in_reach_zone`; station boardings
  originating from newly covered Q1 tracts.

#### R3 — Fare integration for last-mile scooter trips from rail stations
*Addresses affordability + utilization gap (Finding 5)*

- **Mechanic:** Scooter trips starting within 400 m of a rail station and ridden
  by a Breeze Card holder are capped at $1.00 (currently ~$3–5+), subsidized
  from a joint MARTA/ATLDOT last-mile fund.
- **Lever:** Negotiate Breeze Card API integration with Bird/Lime; fund from
  MARTA's federal 5307 grant flexibility.
- **Evidence base:** 8% equity-zone utilization despite 6% fleet allocation →
  pricing, not supply alone, suppresses ridership.
- **Metrics to track:** `equity_zone_trip_share` (target: >20%); trip-to-station
  conversion rate in Q1 tracts.

### Priority matrix

| Intervention | Speed of impact | Cost to MARTA | Cost to operators | Equity gain | Recommended order |
|---|---|---|---|---|---|
| R1 — Corral deployment | 3–6 months | Low (permit revision) | Medium (repositioning) | High | **1st** |
| R3 — Fare integration | 6–12 months | Medium (subsidy fund) | Low (API work) | High | **2nd** |
| R2 — Reach sub-zones | 12–18 months | Low (software) | n/a | Very high | **3rd** |

---

## Scope, limitations, and next phase

- **Scope:** City of Atlanta. Scooter GBFS and ATLDOT equity data align with city
  limits; MARTA's full network spans Fulton/DeKalb/Clayton, so regional
  job-access figures are cited from published reports rather than recomputed.
- **Zone geometry update (Jun 2026):** MARTA Reach zone polygons replaced with
  official GTFS-Flex MultiPolygon boundaries from `tracker.itsmarta.com/otp`.
  Script `00_build_zones.py` fetches them automatically. Equity zone polygons
  remain approximate (no public GIS source for ATLDOT zones).
- **GBFS timing caveat:** Scooter scarcity conclusions hold across ≥3 captured
  windows (weekday AM, PM, weekend midday); single-snapshot findings treated as
  directional only.
- **Phase 3 (deferred):** HIN protected-lane intersection analysis (uncertainty 4);
  full 30/45-minute job-access isochrone computation by income quartile.

## Sources

- MARTA Reach FAQ — https://itsmarta.com/reachfaq.aspx
- MARTA developer/GTFS — https://itsmarta.com/app-developer-resources.aspx
- ATLDOT micromobility equity report — https://www.atlantaga.gov/home/showdocument?id=62873
- ARC Human Services Transportation Plan — https://atlantaregional.org/resources/human-services-transportation-plan/
- ATL Job Access report — https://atltransit.ga.gov/wp-content/uploads/2022/04/Job-Access.pdf
- Vision Zero Action Plan / High Injury Network — https://www.atlantaga.gov/home/showpublisheddocument?id=48105
- Urban Opportunity Agenda (job-access value) — https://uoa.cnt.org/strategies/job-access-and-transportation/
- Bird × Atlanta Housing partnership — https://www.bird.co/blog/bird-atlanta-housing-equitable-mobility-partnership/
- Clayton County bus natural experiment — https://journals.sagepub.com/doi/10.1177/00420980231159569
