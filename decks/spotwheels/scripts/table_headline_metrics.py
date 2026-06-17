"""Generate booktabs LaTeX fragment for headline metrics (US units)."""
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT.parents[1] / "value" / "outputs" / "tables" / "headline_metrics.csv"
OUT = ROOT / "tables" / "table_headline_metrics.tex"

ROWS = [
    ("metric", "value", "label"),
    ("pct_tracts_scooter_reachable_low_income", "69.2\\%", "Q1 tracts scooter-reachable (inflated by core)"),
    ("median_dist_rail_low_income_m", "1.5 mi", "Median walk to nearest rail (Q1)"),
    ("pct_low_income_pop_in_reach_zone", "30.8\\%", "Q1 population inside MARTA Reach"),
    ("median_dist_nearest_scooter_low_income_m", "810 ft", "Median distance to scooter (Q1 aggregate)"),
]


def fmt_dist_m(m: float) -> str:
    miles = m / 1609.344
    if miles >= 0.5:
        return f"{miles:.1f} mi"
    feet = round(m * 3.28084)
    return f"{feet:,} ft".replace(",", "{,}")


def main() -> None:
    df = pd.read_csv(DATA, index_col=0)
    lines = [
        "\\begin{tabular}{@{}lr@{}}",
        "\\toprule",
        "\\textbf{Metric} & \\textbf{Value} \\\\",
        "\\midrule",
    ]
    for key, fallback, label in ROWS[1:]:
        if key in df.index:
            raw = float(df.loc[key, "value"])
            if "pct" in key:
                val = f"{raw:.1f}\\%"
            elif "dist" in key:
                val = fmt_dist_m(raw)
            else:
                val = str(raw)
        else:
            val = fallback
        lines.append(f"{label} & {val} \\\\")

    lines += ["\\bottomrule", "\\end{tabular}"]
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Wrote {OUT}")


if __name__ == "__main__":
    main()
