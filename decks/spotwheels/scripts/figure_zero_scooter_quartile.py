"""Bar chart: % tracts with zero scooters within 400 m, by income quartile."""
from pathlib import Path

import matplotlib.pyplot as plt
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT.parents[1] / "value" / "outputs" / "tables" / "gap_summary_by_income.csv"
OUT = ROOT / "figures" / "figure_zero_scooter_quartile.pdf"

# Deck palette
SPOT_GREEN = "#2A9D6A"
MARTA_RED = "#C41230"
CHARCOAL = "#2E4057"
CREAM = "#F8FAFC"
WARM_GRAY = "#64748B"

def main() -> None:
    df = pd.read_csv(DATA)
    labels = ["Q1\nLowest", "Q2", "Q3", "Q4\nHighest"]
    values = df["pct_tracts_zero_scooters"].tolist()
    colors = [MARTA_RED if v == max(values) else SPOT_GREEN for v in values]
    colors[0] = MARTA_RED  # highlight Q1

    fig, ax = plt.subplots(figsize=(7, 4.2))
    fig.patch.set_facecolor(CREAM)
    ax.set_facecolor(CREAM)

    bars = ax.bar(labels, values, color=colors, width=0.55, edgecolor="none")
    for bar, val in zip(bars, values):
        ax.text(
            bar.get_x() + bar.get_width() / 2,
            bar.get_height() + 1.2,
            f"{val:.1f}%",
            ha="center",
            va="bottom",
            fontsize=14,
            fontweight="bold",
            color=CHARCOAL,
        )

    ax.set_ylim(0, 68)
    ax.set_ylabel("% of tracts with zero scooters within \u00bc mi", fontsize=12, color=CHARCOAL)
    ax.set_title(
        "Peripheral low-income tracts are the most likely scooter deserts",
        fontsize=13,
        fontweight="bold",
        color=CHARCOAL,
        pad=12,
    )
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.spines["left"].set_color(WARM_GRAY)
    ax.spines["bottom"].set_color(WARM_GRAY)
    ax.tick_params(colors=CHARCOAL, labelsize=11)
    ax.yaxis.grid(True, linestyle="--", alpha=0.35, color=WARM_GRAY)
    ax.set_axisbelow(True)

    fig.tight_layout()
    OUT.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(OUT, bbox_inches="tight", facecolor=CREAM)
    fig.savefig(OUT.with_suffix(".png"), bbox_inches="tight", facecolor=CREAM, dpi=150)
    plt.close(fig)
    print(f"Wrote {OUT}")

if __name__ == "__main__":
    main()
