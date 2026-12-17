"""Collect complete numeric lines from the original plotting calls in isolated copies."""

import os, sys, shutil, tempfile, runpy, subprocess
from pathlib import Path
from unittest.mock import patch
import matplotlib

matplotlib.use("Agg")
from matplotlib.figure import Figure
import numpy as np
from export import project, save, ROOT

commands = {
    "16v": "scripts/plot_results.py",
    "20": "run_comparison.py",
    "24": "run_analysis.py",
    "30": "-m cccv_charger --output results/charge.csv --plot results/charge.png",
    "36": "scripts/plot_results.py",
    "56": "-m battery_isc --out output",
    "90": "-m cpw --output output",
    "92": "-m scurve --output output",
    "94": "-m scara --output output",
    "98": "scripts/plot_results.py",
    "184": "scripts/plot_results.py",
    "186": "scripts/plot_results.py",
    "198": "avr_pss_tuning.py --output-dir outputs",
    "202": "foc_servo.py --output-dir outputs",
    "206": "gripper_impedance.py --output-dir outputs",
    "222": "-m imu_ekf",
}
for k in "55 57 59 65 67 71 73 75 77 79 81 83 85 87 89 91 95 97 99 208 212 218".split():
    commands[k] = "main.py"
for k in ["208", "212", "218"]:
    commands[k] += " --output-dir artifacts"


def capture(fig, *args, **kwargs):
    if key == "98":
        Path(args[0]).touch()  # caller copies the image inside the scratch directory
    for axis in fig.axes:
        for line in axis.lines:
            if len(line.get_xdata()) < 4:
                continue
            try:
                x, y = (
                    np.array(line.get_xdata(), float),
                    np.array(line.get_ydata(), float),
                )
            except (TypeError, ValueError):
                continue
            if not (
                np.all(np.diff(x) > 0) and np.all(np.isfinite(y)) and np.ptp(y) > 1e-12
            ):
                continue
            candidates.append((x, y))
            print(
                "PICK",
                key,
                len(candidates) - 1,
                axis.get_xlabel(),
                axis.get_ylabel(),
                line.get_label(),
                len(x),
                flush=True,
            )


def collect(key):
    src = ROOT / "16-volt-var" if key == "16v" else project(key)
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp) / src.name
        shutil.copytree(
            src, root, ignore=shutil.ignore_patterns("__pycache__", ".venv", "build")
        )
        os.chdir(root)
        sys.path.insert(0, str(root))
        if key == "36":
            subprocess.run(["sh", "sim/run_spice.sh"], check=True)
        if key == "186":
            subprocess.run(
                [
                    sys.executable,
                    "inrush.py",
                    "--out",
                    "output/demo",
                    "--work-dir",
                    "output/ngspice",
                ],
                check=True,
            )
        sys.argv = commands[key].split()
        with patch.object(Figure, "savefig", capture):
            try:
                if sys.argv[0] == "-m":
                    sys.argv.pop(0)
                    runpy.run_module(sys.argv[0], run_name="__main__", alter_sys=True)
                else:
                    runpy.run_path(sys.argv[0], run_name="__main__")
            except SystemExit as ex:
                if ex.code:
                    raise


if __name__ == "__main__":
    specs = Path(__file__).with_name("channels.txt").read_text().splitlines()
    if len(sys.argv) == 1:
        for spec in specs:
            subprocess.run([sys.executable, __file__, spec.split()[0]], check=True)
    else:
        key = sys.argv[1]
        spec = next(line for line in specs if line.split()[0] == key)
        _, picks, axis, unit, names = spec.split(" ", 4)
        candidates = []
        collect(key)
        series = [candidates[int(i)] for i in picks.split(",")]
        x = series[0][0]
        assert all(np.array_equal(x, t) for t, y in series)
        if axis in ("s", "ms", "ns", "min", "h", "years"):
            axis = f"Time ({axis})"
        cmd = commands[key].split()
        src = cmd[0] if cmd[0] != "-m" else cmd[1] + "/__main__.py"
        save(key, axis, unit, names, {"Reference": [x] + [y for t, y in series]}, src)
