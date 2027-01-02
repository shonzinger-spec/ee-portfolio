"""Plot the demo to docs/img/fleet_dispatch.png.

Run from the project folder: python3 scripts/plot_results.py
"""
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from v2g.examples import load  # noqa: E402
from v2g.io import plot  # noqa: E402
from v2g.model import compare  # noqa: E402


def main() -> None:
    prices, fleet, config = load(ROOT / "examples" / "demo.json")
    out = ROOT / "docs" / "img" / "fleet_dispatch.png"
    plot(prices, fleet, config, compare(prices, fleet, config), out)
    print(out)


if __name__ == "__main__":
    main()
