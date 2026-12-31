"""Break one rule at a time and require a test assertion to fail."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
MUTANTS = {
    "frequency does not matter": ("per_cap = dt / cfg.stage_capacitance_f", "per_cap = 25000 * cfg.period_s * 2e-7 * 25000 / cfg.switching_frequency_hz / cfg.stage_capacitance_f"),
    "one diode drop missing": ("current = (up - down - drop) / resistance", "current = (up - down) / resistance"),
    "diodes conduct both ways": ("into_ac[j] = current if current > 0.0 else 0.0", "into_ac[j] = current"),
    "AC column charge not shared": ("up_flow += into_dc[j] - into_ac[j]", "up_flow = into_dc[j] - into_ac[j]"),
    "DC column charge not shared": ("down_flow += into_dc[j] - into_ac[j + 1]", "down_flow = into_dc[j] - into_ac[j + 1]"),
    "load draws no charge": ("up_flow, down_flow = 0.0, -load", "up_flow, down_flow = 0.0, 0.0"),
    "charging energy is free": ("(battery - drawn_w / bus)", "(battery - output * load / 0.82 / bus)"),
    "converter loss ignored": ("drawn_w = secondary_w / eta if", "drawn_w = secondary_w if"),
    "bus does not sag": ("secondary = drive[k] * bus", "secondary = drive[k] * cfg.bus_voltage_v"),
    "path loss not counted": ("path_j += resistance * current * current * dt", "path_j += 0.0"),
    "ripple hidden": ("output_by_period[-1][2] - output_by_period[-1][1]", "0.05"),
    "average taken over the whole run": ("mean, _, _ = output_by_period[-1]", "mean = sum(v[0] for v in output_by_period) / periods"),
    "unsettled run called settled": ("settled = abs(mean - earlier) <= 0.002 * max(abs(mean), 1.0)", "settled = True"),
    "secondary sampled at its zero crossings": ("detail.append(((period * per_period + k) * dt, secondary,", "detail.append(((period * per_period + k) * dt, drive[k // 100 * 100] * bus,"),
    "surge not reported": ("peak_input = max(peak_input, average_input)", "peak_input = average_input"),
    "stage count wrong in the ideal sum": ("return self.stages * max(0.0, 2 *", "return (self.stages - 1) * max(0.0, 2 *"),
    "textbook drop formula wrong": ("2 * n ** 3 / 3 + n ** 2 / 2 - n / 6", "n ** 3 / 3 + n ** 2 / 2 - n / 6"),
    "unstable time step accepted": ("if fastest * self.dt_s > 1.2:", "if False:"),
    "invalid numbers accepted": ("if not all(math.isfinite(v) for v in vars(self).values()):", "if False:"),
}


def run(text: str) -> subprocess.CompletedProcess:
    with tempfile.TemporaryDirectory(prefix="ion-mutant-") as temp:
        for folder in ("ion", "tests"):
            shutil.copytree(ROOT / folder, Path(temp) / folder, ignore=shutil.ignore_patterns("__pycache__"))
        (Path(temp) / "ion/model.py").write_text(text)
        return subprocess.run([sys.executable, "-B", "-m", "pytest", "-qx", "-p", "no:cacheprovider", "tests"], cwd=temp,
                              env={**os.environ, "PYTHONPATH": temp}, capture_output=True, text=True)


def main() -> int:
    source = (ROOT / "ion/model.py").read_text()
    result = run(source)
    if result.returncode:
        raise SystemExit("FAIL: tests fail before any mutation\n" + result.stdout)
    for name, (old, _) in MUTANTS.items():
        assert source.count(old) == 1, name
    with ThreadPoolExecutor(os.cpu_count() or 2) as pool:
        for name, result in zip(MUTANTS, pool.map(lambda name: run(source.replace(*MUTANTS[name])), MUTANTS)):
            # A crash or a numerical overflow is not a test catching the fault.
            if result.returncode != 1 or "\nFAILED " not in result.stdout or "\nERROR " in result.stdout:
                raise SystemExit(f"FAIL: mutant not caught by a test: {name}\n{result.stdout}")
            print("CAUGHT", name, flush=True)
    print(f"PASS: {len(MUTANTS)}/{len(MUTANTS)} mutants caught")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
