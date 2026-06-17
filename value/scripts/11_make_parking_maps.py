"""11 - Render improper-parking maps.

Maps:
    1. parking_violations_proxy.png - scooters colored by whether they trip a
       proxy-violation rule, over parks / beltline context.
    2. complaints_density.png       - scooter complaint points over tracts.

Run after 10_analyze_parking_impact.py:
    python 11_make_parking_maps.py
"""

from __future__ import annotations

import geopandas as gpd
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.patches import Patch

import config as C


def _load(name: str):
    path = C.PROCESSED_DIR / name
    gdf = gpd.read_file(path) if path.exists() else None
    return gdf if (gdf is not None and not gdf.empty) else None


def map_violations(scoot, tracts, parks, trails):
    fig, ax = plt.subplots(figsize=(9, 9))
    if tracts is not None:
        tracts.plot(ax=ax, color="white", edgecolor="lightgrey", linewidth=0.3)
    if parks is not None:
        parks.plot(ax=ax, color="#bfe3bf", alpha=0.6)
    if trails is not None:
        trails.plot(ax=ax, color="orange", linewidth=1.0, alpha=0.7)

    ok = scoot[~scoot["any_violation"]]
    bad = scoot[scoot["any_violation"]]
    ok.plot(ax=ax, color="#3a7", markersize=4, alpha=0.5)
    bad.plot(ax=ax, color="#d22", markersize=10, alpha=0.8)

    handles = [
        Line2D([0], [0], marker="o", color="none", markerfacecolor="#3a7",
               markersize=7, label="Compliant (proxy)"),
        Line2D([0], [0], marker="o", color="none", markerfacecolor="#d22",
               markersize=8, label="Proxy violation"),
        Patch(facecolor="#bfe3bf", alpha=0.6, label="Parks"),
        Line2D([0], [0], color="orange", linewidth=1.5, label="Multiuse trail / BeltLine"),
    ]
    ax.legend(handles=handles, loc="upper left")
    ax.set_title("Improperly parked e-scooters (proxy flags) — City of Atlanta")
    ax.axis("off")
    fig.tight_layout()
    fig.savefig(C.MAPS_DIR / "parking_violations_proxy.png", dpi=150)
    plt.close(fig)
    print("[11] parking_violations_proxy.png")


def map_complaints(complaints, tracts):
    if complaints is None:
        print("[11] skip complaints map (no scooter complaints layer)")
        return
    fig, ax = plt.subplots(figsize=(9, 9))
    if tracts is not None:
        tracts.plot(ax=ax, color="white", edgecolor="lightgrey", linewidth=0.3)
    complaints.plot(ax=ax, color="#b30", markersize=18, alpha=0.7)
    handles = [Line2D([0], [0], marker="o", color="none", markerfacecolor="#b30",
                      markersize=8, label="Scooter parking complaint")]
    ax.legend(handles=handles, loc="upper left")
    ax.set_title("Reported scooter parking complaints (SeeClickFix) — Atlanta")
    ax.axis("off")
    fig.tight_layout()
    fig.savefig(C.MAPS_DIR / "complaints_density.png", dpi=150)
    plt.close(fig)
    print("[11] complaints_density.png")


def main():
    scoot = _load("scooters_parking_flags.geojson")
    if scoot is None:
        raise SystemExit("[11] Run 10_analyze_parking_impact.py first.")
    tracts = _load("tract_gap_metrics.geojson") or _load("atlanta_tracts.geojson")
    parks = _load("parking_context_parks.geojson")
    trails = _load("parking_context_trails.geojson")
    complaints = _load("scooter_complaints.geojson")

    map_violations(scoot, tracts, parks, trails)
    map_complaints(complaints, tracts)
    print(f"[11] Maps written to {C.MAPS_DIR}")


if __name__ == "__main__":
    main()
