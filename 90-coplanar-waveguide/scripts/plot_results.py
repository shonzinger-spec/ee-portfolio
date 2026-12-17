"""Run the project's own CLI with its default example inputs into a scratch
folder and keep the result figures as tracked images in docs/img/.

Usage (from the project folder):  python3 scripts/plot_results.py
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FIGURES = {"width_gap_sweep.png": "width_gap_sweep.png", "width_sensitivity.png": "width_sensitivity.png"}


def main() -> None:
    img_dir = ROOT / "docs" / "img"
    img_dir.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        env = dict(os.environ, PYTHONPATH=str(ROOT), MPLBACKEND="Agg",
                   MPLCONFIGDIR=str(Path(tmp) / "mpl"))
        out = Path(tmp) / "output"
        subprocess.run([sys.executable, "-m", "cpw", "--output", str(out)],
                       cwd=ROOT, env=env, check=True, stdout=subprocess.DEVNULL)
        for src, dst in FIGURES.items():
            shutil.copyfile(out / src, img_dir / dst)
            print(f"wrote {img_dir / dst}")


if __name__ == "__main__":
    main()
