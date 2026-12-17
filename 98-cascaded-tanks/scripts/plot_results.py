"""Run the example cascade scenarios and save the response figure(s) to docs/img/.

Usage (from the project folder): PYTHONPATH=. python scripts/plot_results.py
"""
from __future__ import annotations

import shutil
import tempfile
from pathlib import Path

from tankcascade.io import load_config, run

ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    config, scenarios = load_config(ROOT / "examples" / "cascade.json")
    img = ROOT / "docs" / "img"
    img.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        run(config, scenarios, Path(tmp))
        for sc in scenarios:
            dst = img / f"{sc.name}.png"
            shutil.copyfile(Path(tmp) / sc.name / "response.png", dst)
            print(f"wrote {dst}")


if __name__ == "__main__":
    main()
