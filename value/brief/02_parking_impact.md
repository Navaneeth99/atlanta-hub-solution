# Improperly Parked E-Scooters: Three-Stakeholder Impact

**Problem-Solving Brief · City of Atlanta · Companion to the first/last-mile diagnostic**

> Evidence tagging: **[SOURCE]** = cited regulation/dataset/published study.
> **[VALIDATED]** = computed from this repo's `outputs/` once the pipeline runs.
> **[REQUIRES DATA]** = pending a pipeline run (script noted). No numbers invented;
> all cost figures are transparent scenario ranges from `config.COST_MODEL`.

---

## 1. Executive Summary

**Primary finding.** Improper scooter parking is not a cosmetic nuisance — it
imposes measurable, compounding costs on all three stakeholders, and it
*directly undermines the first/last-mile access this project is trying to
create*: a scooter blocking a curb ramp or bus stop converts a mobility asset
into a mobility barrier for the exact riders (wheelchair users, low-vision,
elderly) who depend most on the sidewalk-to-transit connection.

**Three supporting points.**
1. **Operators bear direct financial and permit risk.** Each device parked in
   violation is a separate **$1,000 civil offense**, devices are impounded at the
   operator's expense, impounded units still count against the fleet cap, and
   repeated violations can **reduce or revoke the permit**. [SOURCE: Ord. 20-O-1174; Admin Regs]
2. **Riders and pedestrians absorb a safety and access tax.** Peer-city field
   studies find only **~28% of scooters are fully compliant**, ~76% fail at least
   one rule, and **~12% of violations obstruct ADA ramps/hydrants** — the
   highest-harm category. [SOURCE: PSU; PBOT]
3. **Government carries a large, largely invisible enforcement burden.** The city
   guarantees a 2-hour response window and funds DPW impound/storage/disposal.
   In just the first 6 months of the permit program, Atlanta recorded **6,808
   parking enforcement actions** (4,330 DPW street-scan impounds + 612 311
   reports + 1,866 direct-to-company reports) — driven primarily by proactive DPW
   scanning, not reactive complaints. [SOURCE: City of Atlanta 90-Day SDMD
   Report, April 2019] SeeClickFix's 3 scooter complaints are therefore expected:
   they represent < 1% of the real enforcement volume.

**Value at stake (measurement method).** For a snapshot fleet of ~7,200 observed
available devices [VALIDATED: script 03 logged 7,211 on 2026-06-15], applying the
literature non-compliance range yields the per-snapshot violation count and the
company/government cost scenarios in `stakeholder_cost_model.csv` [REQUIRES DATA: 10].

**Decisions required.**
- Whether to mandate **lock-to / designated corrals** at the highest-violation
  nodes (the single highest-leverage compliance intervention in the literature). [SOURCE: PSU/PBOT]
- Whether to tie **permit fleet caps to measured compliance** rather than flat counts.
- Whether to prioritize corrals in **Communities of Concern** so enforcement does
  not become a regressive burden.

**Economic pathway.** Fewer violations lower operator fines/labor (margin),
reduce city enforcement spend (cash), and protect the sidewalk-to-transit chain
that makes the broader microtransit thesis viable (access -> ridership -> revenue).

---

## 2. SCQ Context

### Situation
- Atlanta permits **Bird and Lime**; devices must be parked at a rack, curb, or
  against a building leaving **5 ft clear** for pedestrians; no parking in parks,
  bike lanes, bus stops, crosswalks, or the BeltLine no-parking corridor. [SOURCE: ATL311 KB; City Code Sec. 150]
- Enforcement runs through **ATL311** (complaint intake); operators must respond
  within **2 hours**; the city may **cite, impound, store, and dispose** at the
  operator's expense. [SOURCE: Admin Regs]
- Penalty is a **$1,000 civil fine per device per offense**. [SOURCE: Ord. 20-O-1174 Sec. 150-401(b)]

### Complication
- Compliance is poor wherever there is no dedicated parking: **~28% fully
  compliant; 76% fail >=1 rule; 59% fail >=2**; corrals and parkable curb space
  are the strongest predictors of compliance. [SOURCE: PSU "Congested Sidewalks"]
- **~12% of violations are severe access obstructions** (ADA ramps, etc.), the
  category that most harms disabled and low-vision pedestrians. [SOURCE: PBOT]
- This **erodes the first/last-mile gain**: the same device meant to bridge the
  ~2.3 km gap from low-income tracts to MARTA rail [VALIDATED: 06 gap_summary]
  becomes a sidewalk hazard when mis-parked.

### Question
What is the magnitude of improper-parking impact on operators, riders/
pedestrians, and the city — and where is it concentrated?
- Sub-Q1: How many parked devices trip a proxy-violation rule, and where?
- Sub-Q2: What is the cost/exposure to each stakeholder?
- Sub-Q3: Is the burden distributed equitably across income areas?

---

## 3. Three-Stakeholder Impact (MECE)

```mermaid
flowchart TD
    root[ImproperParking]
    root --> company[Company]
    root --> people[RidersPedestrians]
    root --> gov[Government]
    company --> c1["Fines + impound + repositioning labor + permit risk"]
    people --> p1["Blocked ramps/stops, fall hazards, lost access"]
    gov --> g1["311 intake + DPW impound + liability + ROW equity"]
```

### Branch A — Company / operator
- **Hypothesis:** Per-snapshot violation volume drives material fine exposure,
  repositioning labor, and impound cost; permit risk is the tail threat.
- **Metrics:** `est_violating_devices`, `company_cost_usd_per_snapshot` (low/med/
  high) — **[REQUIRES DATA: 10]** from `stakeholder_cost_model.csv`.
- **Customer/business impact:** higher operating cost per trip; clustered
  mis-parking ("pile-ups") also signals rebalancing inefficiency. Flag
  `cluster_pileup` count **[REQUIRES DATA: 10]**.

### Branch B — Riders & pedestrians
- **Hypothesis:** A non-trivial share of devices block transit access or sit in
  parks/on buildings, disproportionately harming wheelchair/low-vision/elderly.
- **Metrics:** `blocks_transit`, `in_park`, `on_building` counts; exposed
  population via ACS (zero-vehicle, elderly) **[REQUIRES DATA: 10]**;
  `parking_violations_proxy.png` map **[REQUIRES DATA: 11]**.
- **Impact:** every transit-blocking device degrades the first/last-mile chain
  this project exists to strengthen — the harm is self-inflicted on the thesis.

### Branch C — Government
- **Hypothesis:** Enforcement cost scales with violation volume; the dominant
  channel is **proactive DPW street scanning**, not reactive 311 — so complaint
  counts vastly understate the city's enforcement burden.
- **Validated anchors (city records):** In the first 6 months of the permit
  program (Feb–Jul 2019), Atlanta logged **1,866 direct-to-company reports, 612
  reports to 311, and 4,330 DPW street-scan impounds — 6,808 total parking
  enforcement actions** in ~6 months with only ~6,000 devices permitted.
  [SOURCE: City of Atlanta 90-Day SDMD Report, April 2019;
  https://citycouncil.atlantaga.gov/Home/ShowDocument?id=1720]
- **Why SeeClickFix shows only 3 complaints:** SeeClickFix is one sub-channel of
  311, which itself accounts for ~9% of total enforcement actions in the 2019 data
  (612/6,808). SeeClickFix is a floor — likely < 1% of real volume.
- **Metrics:** `complaints_summary.csv` `pct_over_2hr` **[REQUIRES DATA: 09/10]**;
  `government_cost_usd_per_snapshot` scenarios **[REQUIRES DATA: 10]**.
- **Impact:** DPW street-scan staffing + impound/storage/disposal is the largest
  city cost driver; ROW management + ADA/Vision-Zero liability; equity risk if
  enforcement burden concentrates in Communities of Concern.

**MECE check:** who pays money (company), who loses safety/access (people), who
funds enforcement and carries liability (government) — exhaustive and
non-overlapping for parking-violation impact.

---

## 4. Analysis & Evidence Plan

| # | Claim to test | Data / script | Output | Tag |
|---|---|---|---|---|
| 1 | X% of parked devices trip a proxy violation | GBFS + context (08,10) | `parking_proxy_metrics.csv` | [REQUIRES DATA] |
| 2 | Company per-snapshot cost range | cost model (10) | `stakeholder_cost_model.csv` | [REQUIRES DATA] |
| 3 | N devices block transit / ADA access | GBFS + transit layer (08,10) | proxy table + map | [REQUIRES DATA] |
| 4 | Complaint volume + response-time gap vs 2hr | SeeClickFix (09,10); 2019 city records for scale | `complaints_summary.csv` | [REQUIRES DATA] / [SOURCE] |
| 5 | Burden differs by income quartile | join to tracts (10) | `parking_proxy_by_income.csv` | [REQUIRES DATA] |

**Validated anchors (no run needed):** $1,000/offense fine, 2-hour rule,
impound-at-operator-expense, permit-revocation lever [SOURCE]; 28% compliant /
76% fail / 12% severe [SOURCE]; ~7,211 devices observed in a single snapshot
[VALIDATED: 03].

---

## Limitations
- GBFS cannot measure the 5-ft rule directly; flags (`in_park`, `on_beltline`,
  `blocks_transit`, `cluster_pileup`) are **proxies** calibrated against
  peer-city compliance rates. `on_building` is reported but **excluded** from the
  violation count, since parking against a building with 5 ft clearance is
  permitted. The `blocks_transit` flag is computed against the **GTFS stop set**
  already downloaded in script 01 (no dependency on the flaky ATLDOT host).
- One snapshot biases counts; `idle_abandoned` needs >=2 GBFS snapshots.
- SeeClickFix is one sub-channel of 311. Per the city's own 2019 enforcement
  records, 311 accounted for only ~9% of total parking enforcement actions
  (612 out of 6,808) — DPW proactive street scans are the dominant mechanism.
  Treat SeeClickFix complaint counts as a **floor, likely < 1% of real volume**.
- Cost outputs are **scenario ranges** from `config.COST_MODEL`, not official totals.

## Sources
- City Code Sec. 150 / Ordinance 20-O-1174 — https://www.atlantaga.gov/home/showdocument?id=45595
- ATLDOT Administrative Regulations — https://www.atlantaga.gov/home/showdocument?id=44650
- ATL311 SDMD removal KB — https://www.atl311.com/en-us/knowledgearticle/?code=KB0012884
- PSU "Congested Sidewalks" (parking compliance) — https://pdxscholar.library.pdx.edu/usp_fac/347/
- PBOT E-Scooter Parking Solutions — https://www.portland.gov/transportation/regulatory/escooterpdx/documents/appendix-b-e-scooter-parking-solutions/download
- ATLDOT micromobility report (fees, geofencing) — https://www.atlantaga.gov/home/showdocument?id=62873
