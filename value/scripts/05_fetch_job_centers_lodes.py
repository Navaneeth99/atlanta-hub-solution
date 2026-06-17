"""05 - Fetch LEHD LODES jobs and aggregate to Atlanta tracts.

Downloads Georgia Workplace Area Characteristics (jobs by work census block),
uses the LODES crosswalk to roll blocks up to tracts, splits jobs into low- vs
high-wage tiers, and writes per-tract job counts for the gap analysis.

LODES wage tiers (WAC fields):
    CE01 = jobs paying <= $1,250/month   (low wage)
    CE02 = jobs paying $1,251-$3,333/month
    CE03 = jobs paying > $3,333/month     (high wage)

Outputs:
    data/raw/ga_wac.csv.gz, data/raw/ga_xwalk.csv.gz
    data/processed/jobs_by_tract.csv   (GEOID, jobs_total, jobs_low_wage, jobs_high_wage)

Run: python 05_fetch_job_centers_lodes.py
"""

from __future__ import annotations

import pandas as pd

import config as C

SESSION = C.make_session()


def _download(url: str, dest_name: str) -> "pd.io.parsers.TextFileReader | str":
    dest = C.RAW_DIR / dest_name
    if dest.exists():
        print(f"[05] Using cached {dest}")
        return dest
    print(f"[05] Downloading {url}")
    resp = SESSION.get(url, timeout=300)
    resp.raise_for_status()
    dest.write_bytes(resp.content)
    print(f"[05] Saved {len(resp.content) / 1e6:.1f} MB -> {dest}")
    return dest


def main() -> None:
    wac_path = _download(C.LODES_WAC_URL, "ga_wac.csv.gz")
    xwalk_path = _download(C.LODES_XWALK_URL, "ga_xwalk.csv.gz")

    wac = pd.read_csv(
        wac_path,
        compression="gzip",
        dtype={"w_geocode": str},
        usecols=["w_geocode", "C000", "CE01", "CE02", "CE03"],
    )
    xwalk = pd.read_csv(
        xwalk_path,
        compression="gzip",
        dtype={"tabblk2020": str, "trct": str, "cty": str},
        usecols=["tabblk2020", "trct", "cty"],
    )

    merged = wac.merge(
        xwalk, left_on="w_geocode", right_on="tabblk2020", how="left"
    )

    # Keep only blocks in Atlanta-overlapping counties.
    county_geoids = {C.STATE_FIPS_GA + c for c in C.ATLANTA_COUNTY_FIPS}
    merged = merged[merged["cty"].isin(county_geoids)]

    by_tract = (
        merged.groupby("trct")
        .agg(
            jobs_total=("C000", "sum"),
            jobs_low_wage=("CE01", "sum"),
            jobs_mid_wage=("CE02", "sum"),
            jobs_high_wage=("CE03", "sum"),
        )
        .reset_index()
        .rename(columns={"trct": "GEOID"})
    )

    out = C.PROCESSED_DIR / "jobs_by_tract.csv"
    by_tract.to_csv(out, index=False)
    print(
        f"[05] Wrote jobs for {len(by_tract)} tracts -> {out} "
        f"(total jobs={int(by_tract['jobs_total'].sum()):,})"
    )


if __name__ == "__main__":
    main()
