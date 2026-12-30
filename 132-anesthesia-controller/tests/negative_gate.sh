#!/usr/bin/env bash
# Remove one control or supervisor rule at a time and require a test to fail.
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
exec python3 - "$root" <<'PY'
from pathlib import Path
import shutil, subprocess, sys, tempfile
root = Path(sys.argv[1])
source = (root / "anesthesia_sim/model.py").read_text()
mutants = {
    "command limit removed": ("desired = float(np.clip(cfg.kp_command_per_bis * error + integral, 0, cfg.max_command))",
                              "desired = float(cfg.kp_command_per_bis * error + integral)"),
    "slew limit removed": ("np.clip(desired, command - max_step, command + max_step)", "desired"),
    "controller sign reversed": ("error = measured - cfg.target_bis", "error = cfg.target_bis - measured"),
    "integral winds up": ("if not winds_further:", "if True:"),
    "arrival time used as age": ("last_measured_step = delayed_idx", "last_measured_step = k"),
    "watchdog removed": ("if not latched and stale:", "if False:"),
    "frozen check removed": ("and unchanged_steps * cfg.dt_s >=", "and False and unchanged_steps * cfg.dt_s >="),
    "low limit removed": ("if not latched and low_steps", "if False and low_steps"),
    "input limit removed": ("if not latched and cumulative_input >=", "if False and cumulative_input >="),
    "readings above 100 rejected": ("measured <= 100.0 + READING_MARGIN_BIS", "measured <= 100.0"),
    "latch releases": ("        if latched:\n            command = 0.0", "        latched = latched and stale\n        if latched:\n            command = 0.0"),
    "monitor delay ignored": ("max(0, k - delay)", "k"),
}
with tempfile.TemporaryDirectory() as tmp:
    for folder in ("anesthesia_sim", "tests", "examples"):
        shutil.copytree(root / folder, Path(tmp) / folder, ignore=shutil.ignore_patterns("__pycache__"))
    def run(text):
        (Path(tmp) / "anesthesia_sim/model.py").write_text(text)
        return subprocess.run([sys.executable, "-B", "-m", "unittest", "discover", "-f", "-s", "tests"],
                              cwd=tmp, capture_output=True, text=True)
    if run(source).returncode:
        sys.exit("FAIL: tests fail before any mutation")
    for name, (old, new) in mutants.items():
        assert source.count(old) == 1, name
        result = run(source.replace(old, new))
        if "FAIL:" not in result.stderr or "ERROR:" in result.stderr:
            sys.exit(f"FAIL: mutant not caught by a test: {name}\n{result.stderr}")
        print("CAUGHT", name)
print(f"PASS: {len(mutants)}/{len(mutants)} mutants caught")
PY
