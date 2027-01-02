"""Plot the demo trip to docs/img/hybrid_split.png.

Run from the project folder: python3 scripts/plot_results.py
"""
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from traction.io import plot  # noqa: E402
from traction.model import expand, load, simulate  # noqa: E402


def main() -> None:
    config, segments = load(ROOT / "examples" / "demo.json")
    out = ROOT / "docs" / "img" / "hybrid_split.png"
    plot(simulate(expand(segments, config.dt_s), config), out)
    print(out)


if __name__ == "__main__":
    main()
