"""Plot the demo to docs/img/pcc_harmonics.png.

Run from the project folder: python3 scripts/plot_results.py
"""
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from harmonics import compare, load, plot  # noqa: E402


def main() -> None:
    out = ROOT / "docs" / "img" / "pcc_harmonics.png"
    plot(compare(load(ROOT / "examples" / "demo.json")), out)
    print(out)


if __name__ == "__main__":
    main()
