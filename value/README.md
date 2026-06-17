# MARTA First/Last Mile Diagnostic — City of Atlanta

A data-backed diagnostic of why MARTA + e-scooters still leave a first/last-mile
gap for low-income Atlantans, and the open-data pipeline that quantifies it.

## What's here

```
value/
├── brief/      McKinsey-style problem-solving brief (current-state diagnostic)
├── data/       raw + processed datasets (see data/README.md for sources)
├── scripts/    runnable Python pipeline (fetch → analyze)
└── outputs/    summary tables + maps produced by the pipeline
```

## Quick start

```bash
cd value/scripts
python -m venv .venv && .venv\Scripts\activate    # Windows PowerShell
pip install -r requirements.txt

# one-time: get a free Census API key, then:
copy ..\.env.example ..\.env                       # add CENSUS_API_KEY=...

# fetch raw data (each script is independently runnable)
python 01_fetch_marta_gtfs.py
python 02_fetch_census_acs.py
python 03_fetch_scooter_gbfs.py        # run 3x across different times of day
python 04_fetch_bike_infrastructure.py
python 05_fetch_job_centers_lodes.py

# merge layers + compute gap metrics + maps
python 06_analyze_gaps.py
```

Every claim in `brief/01_current_state_diagnostic.md` is tagged **[VALIDATED]**
(computed from `outputs/`) or **[REQUIRES DATA]** (pending a pipeline run), so
no numbers are invented.

## Scope

City of Atlanta only. Scooter GBFS and ATLDOT equity data align with city
limits; MARTA's full network spans Fulton, DeKalb, and Clayton, so regional
job-access framing is cited from published reports rather than recomputed here.
