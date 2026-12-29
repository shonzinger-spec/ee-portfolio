#!/usr/bin/env python3
"""Break one voter rule at a time and require a test assertion to fail."""

from pathlib import Path
import signal
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
SOURCE = (ROOT / "rps_2oo4.c").read_text(encoding="utf-8")
MUTANTS = {
    "pressure needs three votes": ("pressure_count >= 2u", "pressure_count >= 3u"),
    "pressure needs one vote": ("pressure_count >= 2u", "pressure_count >= 1u"),
    "flow needs three votes": ("flow_count >= 2u", "flow_count >= 3u"),
    "disagreeing alarms cannot vote": ("    return fresh_mask;", "    return healthy_mask;"),
    "pressure limit excluded": ("samples[i] >= threshold", "samples[i] > threshold"),
    "flow limit excluded": ("samples[i] <= threshold", "samples[i] < threshold"),
    "spread limit excluded": ("difference <= (uint32_t)", "difference < (uint32_t)"),
    "age limit excluded": ("age_ms <= max_age_ms", "age_ms < max_age_ms"),
    "sample age ignored": ("(age_ms <= max_age_ms)", "(age_ms <= UINT32_MAX)"),
    "held reset accepted": ("input->manual_reset_request && !state->reset_request_seen",
                            "input->manual_reset_request"),
    "reset ignores faulty channels": ("(reason == 0u) && !trip_condition", "!trip_condition"),
    "starts untripped": ("        state->scram_latched = true;\n        state->trip_reason_mask = RPS_REASON_STARTUP;",
                         "        state->trip_reason_mask = RPS_REASON_STARTUP;"),
}


def run(source: str, folder: Path) -> int:
    (folder / "voter.c").write_text(source, encoding="utf-8")
    subprocess.run(["cc", "-std=c99", "-w", "-I", str(ROOT), str(folder / "voter.c"),
                    str(ROOT / "test_rps_2oo4.c"), "-o", str(folder / "voter")], check=True)
    return subprocess.run([str(folder / "voter")], capture_output=True).returncode


with tempfile.TemporaryDirectory(prefix="rps-2oo4-mutant-") as temporary:
    if run(SOURCE, Path(temporary)) != 0:
        raise SystemExit("FAIL: tests fail before any mutation")
    for name, (old, new) in MUTANTS.items():
        if SOURCE.count(old) != 1:
            raise SystemExit(f"FAIL: could not apply mutant: {name}")
        # A failed assertion aborts. Any other outcome is not a detection.
        if run(SOURCE.replace(old, new), Path(temporary)) != -signal.SIGABRT:
            raise SystemExit(f"FAIL: mutant survived: {name}")
        print(f"CAUGHT {name}")
print(f"PASS: {len(MUTANTS)}/{len(MUTANTS)} mutants caught")
