#!/usr/bin/env bash
# Break one rule at a time and require a test to fail.
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
exec python3 - "$root" <<'PY'
from pathlib import Path
import subprocess, sys, tempfile
root = Path(sys.argv[1])
source = (root / "src/hvil_monitor.c").read_text()
mutants = {
    "short intervals accepted": ("delta >= low && ", ""),
    "long intervals accepted": (" && delta <= high;", "; (void)high;"),
    "repeated level accepted": ("polarity_ok = level != monitor->last_level;", "polarity_ok = true;"),
    "one interval confirms": (": HVIL_CONFIRM_INTERVALS;", ": 1U;"),
    "break clears after a short run": ("? HVIL_RECOVER_INTERVALS :", "? HVIL_CONFIRM_INTERVALS :"),
    "any good edge feeds the watchdog": ("    monitor->valid_edges++;\n", "    monitor->valid_edges++;\n    monitor->last_confirmed_us = timestamp_us;\n"),
    "bad edge keeps the streak": ("monitor->rejected_edges++;\n        monitor->valid_streak = 0U;", "monitor->rejected_edges++;"),
    "bad edge feeds the watchdog": ("monitor->rejected_edges++;", "monitor->rejected_edges++; monitor->last_confirmed_us = timestamp_us;"),
    "break timeout ignored": ("if (elapsed > monitor->break_timeout_us) {", "if (0) {"),
    "break timeout one late": ("if (elapsed > monitor->break_timeout_us) {", "if (elapsed > monitor->break_timeout_us + 1U) {"),
    "break timeout one early": ("if (elapsed > monitor->break_timeout_us) {", "if (elapsed >= monitor->break_timeout_us) {"),
    "open loop at power-up ignored": ("monitor->state == HVIL_BROKEN) {", "monitor->state != HVIL_HEALTHY) {"),
    "poll race trips": ("if (elapsed > UINT32_MAX - monitor->break_timeout_us)", "if (0)"),
    "rollover not handled": ("elapsed = (uint32_t)(now_us - monitor->last_confirmed_us);", "elapsed = now_us > monitor->last_confirmed_us ? now_us - monitor->last_confirmed_us : 0U;"),
    "short timeout accepted": ("break_timeout_us < 4U * (", "break_timeout_us < 3U * ("),
}
with tempfile.TemporaryDirectory() as tmp:
    exe = f"{tmp}/test"
    def run(text):
        Path(tmp, "hvil.c").write_text(text)
        subprocess.run(["cc", "-std=c11", "-O2", "-w", f"-I{root / 'include'}", f"{tmp}/hvil.c",
                        str(root / "tests/test_hvil.c"), "-o", exe], check=True)
        return subprocess.run([exe], capture_output=True, text=True, timeout=60)
    if run(source).returncode:
        sys.exit("FAIL: tests fail before any mutation")
    for name, (old, new) in mutants.items():
        assert source.count(old) == 1, name
        result = run(source.replace(old, new))
        if result.returncode != 1 or "FAIL: " not in result.stderr:
            sys.exit(f"FAIL: mutant survived: {name}")
        print(f"CAUGHT {name} -> {result.stderr.strip()[6:]}")
print(f"PASS: {len(mutants)}/{len(mutants)} mutants caught")
PY
