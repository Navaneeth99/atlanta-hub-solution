"""02 - Fetch Census ACS socioeconomics + TIGER tract geometry for Atlanta.

Pulls tract-level median household income, zero-vehicle households, poverty, and
population from the ACS 5-year API, joins them to TIGERweb tract polygons, clips
to the City of Atlanta bounding box, and writes an analysis-ready GeoJSON with
an income quartile column.

Requires a free Census API key in ../.env (CENSUS_API_KEY=...).

Outputs:
    data/raw/acs_tracts.csv
    data/processed/atlanta_tracts.geojson

Run: python 02_fetch_census_acs.py
"""

from __future__ import annotations

import geopandas as gpd
import pandas as pd

import config as C

SESSION = C.make_session()


def fetch_acs() -> pd.DataFrame:
    if not C.CENSUS_API_KEY:
        raise SystemExit(
            "[02] CENSUS_API_KEY is missing. Copy value/.env.example to value/.env "
            "and add a free key from https://api.census.gov/data/key_signup.html"
        )
    var_codes = list(C.ACS_VARIABLES)
    base = f"https://api.census.gov/data/{C.ACS_YEAR}/acs/acs5"
    frames = []
    for county in C.ATLANTA_COUNTY_FIPS:
        params = {
            "get": ",".join(["NAME", *var_codes]),
            "for": "tract:*",
            "in": f"state:{C.STATE_FIPS_GA} county:{county}",
            "key": C.CENSUS_API_KEY,
        }
        print(f"[02] ACS {C.ACS_YEAR} tracts for county {county}")
        resp = SESSION.get(base, params=params, timeout=60)
        resp.raise_for_status()
        # The Census API returns an HTML/plain-text page (HTTP 200) for an
        # invalid or unactivated key, which breaks JSON parsing. Detect it.
        try:
            rows = resp.json()
        except ValueError:
            snippet = resp.text.strip().splitlines()
            head = snippet[0] if snippet else "(empty response)"
            if "invalid key" in resp.text.lower():
                raise SystemExit(
                    "[02] Census API rejected the key as INVALID.\n"
                    "      Your CENSUS_API_KEY in value/.env is wrong or not yet "
                    "activated.\n"
                    "      Request/activate one (check the confirmation email) at "
                    "https://api.census.gov/data/key_signup.html"
                )
            raise SystemExit(
                f"[02] Census API returned non-JSON content: {head!r}. "
                f"Status={resp.status_code}."
            )
        frames.append(pd.DataFrame(rows[1:], columns=rows[0]))

    df = pd.concat(frames, ignore_index=True)
    df = df.rename(columns=C.ACS_VARIABLES)
    num_cols = list(C.ACS_VARIABLES.values())
    df[num_cols] = df[num_cols].apply(pd.to_numeric, errors="coerce")
    # Negative sentinels (e.g. -666666666) mark suppressed estimates.
    df.loc[df["median_hh_income"] < 0, "median_hh_income"] = pd.NA

    df["GEOID"] = (
        df["state"].str.zfill(2) + df["county"].str.zfill(3) + df["tract"].str.zfill(6)
    )
    df["pct_no_vehicle"] = (
        df["households_no_vehicle"] / df["households_total"]
    ).where(df["households_total"] > 0)
    df["pct_below_poverty"] = (
        df["poverty_below"] / df["poverty_universe"]
    ).where(df["poverty_universe"] > 0)

    df.to_csv(C.RAW_DIR / "acs_tracts.csv", index=False)
    return df


def fetch_tract_geometry() -> gpd.GeoDataFrame:
    """Download TIGERweb tract polygons intersecting the Atlanta bbox."""
    minx, miny, maxx, maxy = C.ATLANTA_BBOX
    params = {
        "where": "1=1",
        "geometry": f"{minx},{miny},{maxx},{maxy}",
        "geometryType": "esriGeometryEnvelope",
        "inSR": "4326",
        "spatialRel": "esriSpatialRelIntersects",
        "outFields": "GEOID",
        "returnGeometry": "true",
        "outSR": "4326",
        "f": "geojson",
    }
    print("[02] Downloading TIGERweb tract geometry for Atlanta bbox")
    resp = SESSION.get(C.TIGER_TRACTS_URL, params=params, timeout=120)
    resp.raise_for_status()
    gdf = C.geojson_to_gdf(resp.json())
    gdf = gdf[["GEOID", "geometry"]].copy()
    return gdf


def main() -> None:
    acs = fetch_acs()
    geom = fetch_tract_geometry()

    gdf = geom.merge(acs, on="GEOID", how="inner")

    # Income quartiles for downstream "low-income vs high-income" comparisons.
    gdf["income_quartile"] = pd.qcut(
        gdf["median_hh_income"], 4, labels=["Q1_low", "Q2", "Q3", "Q4_high"]
    )

    out = C.PROCESSED_DIR / "atlanta_tracts.geojson"
    keep = [
        "GEOID",
        "median_hh_income",
        "income_quartile",
        "pct_no_vehicle",
        "pct_below_poverty",
        "population_total",
        "households_total",
        "geometry",
    ]
    gdf[keep].to_file(out, driver="GeoJSON")
    print(f"[02] Wrote {len(gdf)} Atlanta-area tracts -> {out}")


if __name__ == "__main__":
    main()
