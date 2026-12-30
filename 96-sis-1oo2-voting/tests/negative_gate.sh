#!/usr/bin/env bash
# Break one voting, diagnostic or reset rule at a time and require a test to fail.
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
exec python3 - "$root" <<'PY'
from pathlib import Path
import os, shutil, subprocess, sys, tempfile
root = Path(sys.argv[1])
source = (root / "sis/logic.py").read_text()
mutants = {
    "channel A high ignored": ("pa is not None and pa>=self.config.trip_pressure_bar", "False"),
    "channel B high ignored": ("pb is not None and pb>=self.config.trip_pressure_bar", "False"),
    "trip threshold excluded": ("pa is not None and pa>=self", "pa is not None and pa>self"),
    "starts running": ("trip_latched:bool=True", "trip_latched:bool=False"),
    "trip not latched": ("        if faults:\n            self._latch(faults)", "        self.trip_latched=bool(faults)\n        if faults:\n            self._latch(faults)"),
    "held press accepted": ("pressed=manual_ack and self.ack_released", "pressed=manual_ack"),
    "reset without a press": ("if not pressed or faults", "if faults"),
    "reset with channel A high": ("if pa>=self.config.reset_pressure_bar or pb", "if pb"),
    "reset with channel B high": (" or pb>=self.config.reset_pressure_bar", ""),
    "reset while disagreeing": ("if abs(pa-pb)>self.config.disagreement_limit_bar:", "if False:"),
    "reset with a startup fault": ("faults or self.startup_faults:", "faults:"),
    "clean self-test blocks reset": (" for channel,faults in self.startup_faults.items() if faults}", " for channel,faults in self.startup_faults.items()}"),
    "open loop accepted": ("current<=LOOP_FAULT_LOW_MA", "False"),
    "shorted loop accepted": ("current>=LOOP_FAULT_HIGH_MA", "False"),
    "disagreement ignored": ("if self.disagreement_count>=self.config.disagreement_samples:", "if False:"),
    "one agreement forgets the rest": ("self.recent_disagreements.append(", "disagreement>self.config.disagreement_limit_bar or self.recent_disagreements.clear(); self.recent_disagreements.append("),
    "window never expires": ("deque(maxlen=self.config.disagreement_window)", "deque()"),
    "history survives reset": ("self.recent_disagreements.clear()", "pass"),
    "non-integer counts accepted": ("if isinstance(value,bool) or not isinstance(value,int):", "if False:"),
}
with tempfile.TemporaryDirectory() as tmp:
    for folder in ("sis", "tests", "examples"):
        shutil.copytree(root / folder, Path(tmp) / folder, ignore=shutil.ignore_patterns("__pycache__"))
    def run(text):
        (Path(tmp) / "sis/logic.py").write_text(text)
        return subprocess.run([sys.executable, "-B", "-m", "pytest", "-qx", "-p", "no:cacheprovider", "tests"],
                              cwd=tmp, env={**os.environ, "PYTHONPATH": tmp}, capture_output=True, text=True)
    result = run(source)
    if result.returncode:
        sys.exit("FAIL: tests fail before any mutation\n" + result.stdout)
    for name, (old, new) in mutants.items():
        assert source.count(old) == 1, name
        result = run(source.replace(old, new))
        if result.returncode != 1 or not ("AssertionError" in result.stdout or "assert " in result.stdout or "DID NOT RAISE" in result.stdout):
            sys.exit(f"FAIL: mutant not caught by a test: {name}\n{result.stdout}")
        print("CAUGHT", name)
print(f"PASS: {len(mutants)}/{len(mutants)} mutants caught")
PY
