"""Plot the demo to docs/img/dfig_response.png.

Run from the project folder: python3 scripts/plot_results.py
"""
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from dfig.io import plot  # noqa: E402
from dfig.model import load, simulate  # noqa: E402


def main() -> None:
    config, segments = load(ROOT / "examples" / "demo.json")
    out = ROOT / "docs" / "img" / "dfig_response.png"
    plot(segments, simulate(segments, config), config, out)
    print(out)


if __name__ == "__main__":
    main()
