"""
run_pipeline.py — End-to-end pipeline runner for the Hub Placement Solution.

Usage (from proposed_solution/ directory):
    python run_pipeline.py

Or from the repo root:
    python proposed_solution/run_pipeline.py

Steps:
    1. 01_place_hubs.py   — Fetch bike lanes, optimize hub placement, export GeoJSON
    2. 02_build_maps.py   — Build isochrone maps and comparison dashboard

Both scripts can also be run individually.
"""

from __future__ import annotations
import subprocess
import sys
import time
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent / "scripts"


def run_step(script: str, label: str) -> bool:
    print(f"\n{'='*60}")
    print(f"STEP: {label}")
    print(f"{'='*60}")
    t0 = time.time()
    result = subprocess.run(
        [sys.executable, str(SCRIPTS_DIR / script)],
        capture_output=False,
    )
    elapsed = time.time() - t0
    if result.returncode != 0:
        print(f"\n[ERROR] {label} failed (exit {result.returncode}) after {elapsed:.1f}s")
        return False
    print(f"\n[OK] {label} completed in {elapsed:.1f}s")
    return True


def main() -> None:
    print("Atlanta First/Last-Mile Hub Solution Pipeline")
    print("=" * 60)

    # Use the venv from the value/ directory if it exists
    venv_python = (
        Path(__file__).resolve().parent.parent
        / "value" / ".venv" / "Scripts" / "python.exe"
    )
    if venv_python.exists():
        print(f"Using venv: {venv_python}")
        # Re-exec with the venv python if we're not already using it
        if Path(sys.executable).resolve() != venv_python.resolve():
            import os
            args = [str(venv_python)] + sys.argv
            print(f"Re-launching with venv python …\n")
            os.execv(str(venv_python), args)

    steps = [
        ("01_place_hubs.py",  "Step 1: Hub placement optimization"),
        ("02_build_maps.py",  "Step 2: Interactive map generation"),
    ]

    all_ok = True
    for script, label in steps:
        ok = run_step(script, label)
        if not ok:
            all_ok = False
            print(f"\nPipeline stopped at: {label}")
            print("Fix the error above and re-run, or run scripts individually:")
            for s, l in steps:
                print(f"  python scripts/{s}   # {l}")
            sys.exit(1)

    if all_ok:
        out_dir = Path(__file__).resolve().parent / "outputs" / "maps"
        print(f"\n{'='*60}")
        print("Pipeline complete! Open these files in a browser:")
        for f in sorted(out_dir.glob("*.html")):
            print(f"  {f}")
        print("=" * 60)


if __name__ == "__main__":
    main()
