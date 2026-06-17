"""Standalone script to fetch official MARTA Reach zone boundaries.

Uses Python stdlib only (no pip installs required).
Queries the MARTA OpenTripPlanner GraphQL API and saves
accurate MultiPolygon boundaries to marta_reach_zones.geojson.

Run from anywhere:
    python 00_fetch_reach_zones_now.py
or:
    cd value && python scripts/00_fetch_reach_zones_now.py
"""
import json
import urllib.request
import urllib.error
from pathlib import Path

OTP_URL = "https://tracker.itsmarta.com/otp/routers/default/index/graphql"
ROUTE_IDS = [f"MARTA:993{z:02d}" for z in range(1, 13)]

QUERY = """
query($id: String!) {
  route(id: $id) {
    shortName
    longName
    color
    stops {
      gtfsId
      name
      geometries { geoJson }
    }
  }
}
"""

OUT = Path(__file__).parent.parent / "data" / "processed" / "marta_reach_zones.geojson"


def fetch_zone(route_id: str) -> dict | None:
    payload = json.dumps({"query": QUERY, "variables": {"id": route_id}}).encode()
    req = urllib.request.Request(
        OTP_URL,
        data=payload,
        headers={"Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            data = json.loads(r.read())
    except urllib.error.URLError as e:
        print(f"  ERROR fetching {route_id}: {e}")
        return None
    return (data.get("data") or {}).get("route")


def main() -> None:
    features = []
    for route_id in ROUTE_IDS:
        print(f"Fetching {route_id} ...", end=" ", flush=True)
        route = fetch_zone(route_id)
        if not route:
            print("SKIPPED (no data)")
            continue
        found = False
        for stop in route.get("stops") or []:
            geo = (stop.get("geometries") or {}).get("geoJson")
            if geo and geo.get("type") in ("Polygon", "MultiPolygon"):
                features.append({
                    "type": "Feature",
                    "properties": {
                        "zone": route["shortName"],
                        "name": route["longName"],
                        "gtfsId": stop.get("gtfsId", ""),
                        "color": f"#{route.get('color') or '08608f'}",
                        "provenance": "Official MARTA OTP GraphQL (tracker.itsmarta.com)",
                        "accuracy": "official",
                    },
                    "geometry": geo,
                })
                print(f"OK ({route['shortName']} - {route['longName']})")
                found = True
                break
        if not found:
            print("SKIPPED (no polygon stop)")

    if not features:
        print("\nERROR: no features collected. OTP may be down.")
        return

    fc = {"type": "FeatureCollection", "features": features}
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(fc, indent=2), encoding="utf-8")
    print(f"\nWrote {len(features)} zones -> {OUT}")
    print("Re-run 07_make_maps.py to regenerate the reach map.")


if __name__ == "__main__":
    main()
