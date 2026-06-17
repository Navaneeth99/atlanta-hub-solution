# SpotWheels — Outline

## Audience and rhetoric

| Field | Choice |
|-------|--------|
| **Source** | Existing HTML deck + `value/brief/03_session_handoff.md` + `proposed_solution/IMPROVEMENT_CONTEXT.md` |
| **Audience** | External non-academic — hackathon judges (policy × industry) |
| **Balance** | Logos 30% · Ethos 25% · Pathos 45% |
| **Format** | Beamer (16:9) |
| **Code language** | Python (matplotlib) |
| **One sentence** | *SpotWheels closes Atlanta's last mile by putting scooters where people live — and paying them to keep them there.* |

## Theme

- **Core accent:** SpotGreen `#2A9D6A` — mobility, growth, trust
- **Secondary:** MARTARed `#C41230` — Atlanta transit identity
- **Neutrals:** DeepNavy `#1A2332`, Charcoal `#2E4057`, WarmGray `#64748B`
- **Backgrounds:** Cream `#F8FAFC`, White
- **Frame title:** Left vertical rule (2 mm SpotGreen)
- **Section dividers:** Full-bleed DeepNavy, white text
- **Bullets:** TikZ filled circles in SpotGreen

## The arc

### Act I — Tension (slides 1–4)

1. **Title** — SpotWheels
2. **Opening hook** — *A resident in Southwest Atlanta walks 1.4 mi to rail with no scooter within ¼ mi.*
3. **Stakes** — Bus routes shrink, bike/ped expands, micromobility can bridge the gap — if devices sit at both ends of the trip
4. **Transition** — *Two systems were built for density — not for the people left behind.*

### Act II — Investigation (slides 5–16)

5. **Scooters cluster in the urban core, not in low-income neighborhoods** — heatmap figure
6. **MARTA Reach zones miss dense, car-poor neighborhoods** — population + Reach map
7. **Only 30.8% of lowest-income residents live inside a Reach zone** — headline stat
8. **The double gap compounds: no transit, no scooters, unaffordable fares** — narrative + metrics
9. **Transition** — *The barrier is placement — devices must be near homes and destinations.*
10. **SpotWheels places neighborhood hubspots and pays riders to park there** — solution flow (TikZ)
11. **400 equity-weighted hubs sit at MARTA stops along bike corridors** — hub map
12. **Improper parking costs operators, businesses, and cities** — three-stakeholder slide
13. **SpotWheels hub pricing ($1 unlock, $0.25/min, 10-min geofence cap, loyalty credits)** — partnership model
14. **The app verifies parking and rewards responsible riders** — mockup
15. **Devil's Advocate:** *Why not just deploy more scooters?* — response
16. **Everyone wins when scooters stay at the hub** — value proposition

### Act III — Resolution (slides 17–18)

17. **Pilot three corridors: West End, Lakewood, Vine City** — next steps
18. **Closing** — *SpotWheels closes Atlanta's last mile by putting scooters where people live — and paying them to keep them there.*

## Figures and tables (code-first)

| Asset | Script | Source |
|-------|--------|--------|
| `figure_hub_placement.pdf` | `scripts/figure_hub_placement.py` | `hub_sites.geojson` + bike lanes |
| `scooter_transit_heatmap.png` | existing | `value/outputs/maps/` |
| `population_transit_reach.png` | existing | `value/outputs/maps/` |
| `app_mockup.jpeg` | existing | `hub_app/` |
| `table_headline_metrics.tex` | `scripts/table_headline_metrics.py` | `headline_metrics.csv` |
