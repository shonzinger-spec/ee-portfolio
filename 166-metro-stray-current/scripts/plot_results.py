"""Plot the demo to docs/img/stray_current.png.

Run from the project folder: python3 scripts/plot_results.py
"""
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from traction.io import plot  # noqa: E402
from traction.model import cases, load, run  # noqa: E402


def main() -> None:
    config = load(ROOT / "examples" / "demo.json")
    others = {name: run(c) for name, c in cases(config).items()}
    out = ROOT / "docs" / "img" / "stray_current.png"
    plot(config, others["as built"], others, out)
    print(out)


if __name__ == "__main__":
    main()
