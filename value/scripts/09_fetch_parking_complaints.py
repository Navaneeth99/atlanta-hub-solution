"""09 - Fetch real scooter/dockless parking complaints from SeeClickFix.

ATL311 has no clean open-data download API, but SeeClickFix is one of its public
intake channels with an open REST API. We page through Atlanta issues, keep only
those whose title/description mention a dockless device (scooter, Bird, Lime,
etc.), and write a point layer of complaints with status + timestamps.

If SeeClickFix returns nothing scooter-related (its coverage varies), the script
writes an empty layer and prints a notice to fall back to ATLDOT annual-report
aggregate complaint counts (documented in data/README.md). Complaint counts from
this source are a FLOOR, not the full ATL311 volume.

Outputs:
    data/raw/seeclickfix_raw.json
    data/processed/scooter_complaints.geojson

Run: python 09_fetch_parking_complaints.py
"""

from __future__ import annotations

import json

import geopandas as gpd
import pandas as pd

import config as C

SESSION = C.make_session()
MAX_PAGES = 40          # safety cap; 100 issues/page
PER_PAGE = 100


def is_scooter_related(issue: dict) -> bool:
    text = " ".join(
        str(issue.get(k, "")) for k in ("summary", "description")
    ).lower()
    return any(term in text for term in C.SCOOTER_COMPLAINT_TERMS)


def fetch_complaints() -> tuple[list[dict], list[dict]]:
    """Return (all_raw_issues, scooter_related_issues)."""
    raw: list[dict] = []
    matched: list[dict] = []
    page = 1
    while page <= MAX_PAGES:
        params = {
            "place_url": C.SEECLICKFIX_PLACE,
            "per_page": PER_PAGE,
            "page": page,
            "status": "open,acknowledged,closed,archived",
        }
        print(f"[09] SeeClickFix page {page}")
        resp = SESSION.get(C.SEECLICKFIX_URL, params=params, timeout=60)
        if resp.status_code != 200:
            print(f"[09] SeeClickFix returned HTTP {resp.status_code}; stopping.")
            break
        payload = resp.json()
        issues = payload.get("issues", [])
        if not issues:
            break
        raw.extend(issues)
        matched.extend(i for i in issues if is_scooter_related(i))
        meta = payload.get("metadata", {}).get("pagination", {})
        if not meta.get("next_page"):
            break
        page += 1
    return raw, matched


def to_gdf(issues: list[dict]) -> gpd.GeoDataFrame:
    rows = []
    for i in issues:
        lat, lon = i.get("lat"), i.get("lng")
        if lat is None or lon is None:
            continue
        rows.append(
            {
                "id": i.get("id"),
                "summary": i.get("summary"),
                "status": i.get("status"),
                "created_at": i.get("created_at"),
                "acknowledged_at": i.get("acknowledged_at"),
                "closed_at": i.get("closed_at"),
                "lat": lat,
                "lon": lon,
            }
        )
    if not rows:
        return gpd.GeoDataFrame(geometry=[], crs=C.WGS84)
    df = pd.DataFrame(rows)
    gdf = gpd.GeoDataFrame(
        df, geometry=gpd.points_from_xy(df["lon"], df["lat"]), crs=C.WGS84
    )
    minx, miny, maxx, maxy = C.ATLANTA_BBOX
    return gdf.cx[minx:maxx, miny:maxy]


def main() -> None:
    try:
        raw, matched = fetch_complaints()
    except Exception as exc:  # network or schema surprises -> graceful fallback
        print(f"[09] SeeClickFix fetch failed ({type(exc).__name__}: {exc}).")
        raw, matched = [], []

    (C.RAW_DIR / "seeclickfix_raw.json").write_text(json.dumps(raw))
    gdf = to_gdf(matched)
    out = C.PROCESSED_DIR / "scooter_complaints.geojson"

    if gdf.empty:
        # Write an empty-but-valid layer so downstream loads don't crash.
        gpd.GeoDataFrame(
            {"id": [], "summary": [], "status": [], "created_at": []},
            geometry=[],
            crs=C.WGS84,
        ).to_file(out, driver="GeoJSON")
        print(
            "[09] No scooter-related SeeClickFix complaints found "
            f"(scanned {len(raw)} issues).\n"
            "      FALLBACK: use ATLDOT Dockless Annual Report aggregate complaint\n"
            "      counts in the brief (see data/README.md). Treat complaint\n"
            "      volume as a floor."
        )
        return

    gdf.to_file(out, driver="GeoJSON")
    print(
        f"[09] Wrote {len(gdf)} scooter-related complaints -> {out} "
        f"(scanned {len(raw)} total Atlanta issues)"
    )


if __name__ == "__main__":
    main()
