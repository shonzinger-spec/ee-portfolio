"""Plot the demo sweep to docs/img/gate_resistance_sweep.png.

Run from the project folder: python3 scripts/plot_results.py
"""
from pathlib import Path
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from optimizer import load, plot, sweep  # noqa: E402


def main() -> None:
    parts = load(ROOT / "examples" / "demo.json")
    out = ROOT / "docs" / "img" / "gate_resistance_sweep.png"
    plot(*sweep(np.linspace(0.5, 12.0, 24), *parts), *parts, out)
    print(out)


if __name__ == "__main__":
    main()
