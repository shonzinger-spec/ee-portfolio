#!/usr/bin/env bash
# Break one rule at a time and require a testbench check to fail.
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
exec python3 - "$root" <<'PY'
from pathlib import Path
import shutil, subprocess, sys, tempfile
root = Path(sys.argv[1])
F, D, B = "sensor_filter.v", "direction_decoder.v", "axle_counter_block.v"
mutants = {
    "input filter bypassed": (F, "stable_count >= FILTER_TICKS - 1", "1'b1"),
    "turned-back wheel counted as forward": (D, "from_a && prev == ONLY_B", "from_a"),
    "turned-back wheel counted as reverse": (D, "!from_a && prev == ONLY_A", "!from_a"),
    "counted before the sensors clear": (D, "seen_both <= 1'b1;", "begin seen_both <= 1'b1; a_then_b_pulse <= from_a; end"),
    "single sensor pulse ignored": (D, "if (!seen_both)", "if (1'b0)"),
    "simultaneous sensor change ignored": (D, "if ((now ^ prev) == 2'b11)", "if (1'b0)"),
    "stuck sensor ignored": (D, "if (timer >= SEQUENCE_TIMEOUT - 1) fault <= 1'b1;", "if (1'b0) fault <= 1'b1;"),
    "gap before the count updates": (D, " || a_then_b_pulse || b_then_a_pulse || fault", ""),
    "wheel over a sensor does not lock out": (D, "(prev != CLEAR) || ", ""),
    "exit passage does not lock out": (B, "|| entry_pending || exit_pending;", "|| entry_pending;"),
    "entry passage does not lock out": (B, "|| entry_pending || exit_pending;", "|| exit_pending;"),
    "lockout ignores the total counts": (B, " || (count_difference != 0)", ""),
    "occupied section shown clear": (B, " || (occupancy_count != 0)\n                            || (count_difference != 0)", ""),
    "reset shows clear": (B, "fault || awaiting_verification ||", "fault ||"),
    "held button verifies": (B, "section_verified_clear && !verified_prev", "section_verified_clear"),
    "verified while occupied": (B, "!fault && occupancy_count == 0", "!fault"),
    "verified with a wheel on a sensor": (B, "                && !entry_pending && !exit_pending)", "                )"),
    "exit sensor fault ignored": (B, "entry_fault || exit_fault", "entry_fault"),
    "entry sensor fault ignored": (B, "entry_fault || exit_fault", "exit_fault"),
    "unhealthy sensor ignored": (B, "ok_stable != 4'b1111", "1'b0"),
    "count cross-check removed": (B, " || count_difference != occupancy_count", ""),
    "leaving an empty section ignored": (B, "if (axle_leaves && occupancy_count == 0)", "if (1'b0)"),
    "capacity ignored": (B, "occupancy_count >= MAX_AXLES", "1'b0"),
    "fault clears itself": (B, "            end else if (!fault) begin", "            end else begin fault <= 1'b0;"),
    "totals may not wrap": (B, "if (axle_leaves && occupancy_count == 0)", "if (&count_in || (axle_leaves && occupancy_count == 0))"),
    "simultaneous passages fault": (B, "if (axle_leaves && occupancy_count == 0)", "if (axle_leaves && (axle_enters || occupancy_count == 0))"),
}
with tempfile.TemporaryDirectory() as tmp:
    def run(name=None):
        shutil.copytree(root / "rtl", f"{tmp}/rtl", dirs_exist_ok=True)
        if name:
            file, old, new = mutants[name]
            path = Path(tmp, "rtl", file); text = path.read_text()
            assert text.count(old) == 1, name
            path.write_text(text.replace(old, new))
        subprocess.run(["iverilog", "-g2012", "-s", "tb_axle_counter", "-o", f"{tmp}/sim",
                        *(f"{tmp}/rtl/{f}" for f in (F, D, B)), str(root / "tb/tb_axle_counter.sv")], check=True)
        return subprocess.run(["vvp", f"{tmp}/sim"], capture_output=True, text=True, timeout=60)
    result = run()
    if result.returncode or "PASS:" not in result.stdout:
        sys.exit("FAIL: testbench fails before any mutation\n" + result.stdout)
    for name in mutants:
        result = run(name)
        found = [line for line in result.stdout.splitlines() if "FAIL: " in line]
        if result.returncode == 0 or not found:
            sys.exit(f"FAIL: mutant survived: {name}")
        print(f"CAUGHT {name} -> {found[0][6:]}")
print(f"PASS: {len(mutants)}/{len(mutants)} mutants caught")
PY
