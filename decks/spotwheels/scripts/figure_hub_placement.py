"""Static hub placement map for Beamer slide."""
from pathlib import Path

import geopandas as gpd
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parents[1]
HUBS = ROOT.parents[1] / "proposed_solution" / "outputs" / "hub_sites.geojson"
BIKES = ROOT.parents[1] / "value" / "data" / "processed" / "bike_lanes.geojson"
OUT = ROOT / "figures" / "figure_hub_placement.pdf"

SPOT_GREEN = "#2A9D6A"
MARTA_RED = "#C41230"
CHARCOAL = "#2E4057"
CREAM = "#F8FAFC"
BIKE_BLUE = "#3B82F6"
WARM_GRAY = "#64748B"

def main() -> None:
    hubs = gpd.read_file(HUBS)
    bikes = gpd.read_file(BIKES) if BIKES.exists() else None

    fig, ax = plt.subplots(figsize=(8, 7))
    fig.patch.set_facecolor(CREAM)
    ax.set_facecolor(CREAM)

    if bikes is not None:
        bikes.plot(ax=ax, color=BIKE_BLUE, linewidth=0.4, alpha=0.35, zorder=1)

    hubs.plot(ax=ax, color=SPOT_GREEN, markersize=2.5, alpha=0.75, zorder=2)

    ax.set_title(
        "400 equity-weighted hubs at MARTA stops along bike corridors",
        fontsize=12,
        fontweight="bold",
        color=CHARCOAL,
        pad=10,
    )
    ax.set_axis_off()

    fig.subplots_adjust(left=0.01, right=0.99, top=0.94, bottom=0.01)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(OUT, bbox_inches="tight", pad_inches=0.04, facecolor=CREAM, dpi=200)
    fig.savefig(OUT.with_suffix(".png"), bbox_inches="tight", pad_inches=0.04, facecolor=CREAM, dpi=180)
    plt.close(fig)
    print(f"Wrote {OUT}")

if __name__ == "__main__":
    main()
