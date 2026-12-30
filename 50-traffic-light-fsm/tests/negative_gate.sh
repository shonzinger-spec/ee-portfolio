#!/usr/bin/env bash
# Break one rule at a time and require a testbench check to fail.
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
exec python3 - "$root" <<'PY'
from pathlib import Path
import subprocess, sys, tempfile
root = Path(sys.argv[1])
source = (root / "rtl/traffic_light_fsm.v").read_text()
mutants = {
    "conflicting green": ("lamps={L_GREEN, L_RED};", "lamps={L_GREEN, L_GREEN};"),
    "reset starts green": ("phase<=S_START; timer<=0; next_ns<=1'b1;\n            ns_lamp<=L_RED;", "phase<=S_NS_GREEN; timer<=0; next_ns<=1'b1;\n            ns_lamp<=L_GREEN;"),
    "no clearance after reset": ("S_START: if (timer >= START_LAST)", "S_START: if (1'b1)"),
    "NS yellow cut short": ("S_NS_YELLOW: if (timer >= YELLOW_LAST)", "S_NS_YELLOW: if (1'b1)"),
    "EW yellow cut short": ("S_EW_YELLOW: if (timer >= YELLOW_LAST)", "S_EW_YELLOW: if (1'b1)"),
    "all red cut short": ("S_ALL_RED: if (timer >= RED_LAST)", "S_ALL_RED: if (1'b1)"),
    "NS yellow skipped": ("begin phase_next=S_NS_YELLOW; timer_next=0; end\n            end\n            S_NS_YELLOW", "begin phase_next=S_ALL_RED; timer_next=0; end\n            end\n            S_NS_YELLOW"),
    "emergency ignores minimum NS green": ("(ask_ew && timer >= MIN_LAST)", "ask_ew"),
    "emergency ignores minimum EW green": ("(ask_ns && timer >= MIN_LAST)", "ask_ns"),
    "short NS emergency ignores minimum green": ("S_EM_NS_GREEN: if (!ask_ns && timer >= MIN_LAST)", "S_EM_NS_GREEN: if (!ask_ns)"),
    "NS green never ends": ("timer >= NS_LAST || ", ""),
    "EW green never ends": ("timer >= EW_LAST || ", ""),
    "EW emergency wins a tie": ("if (ask_ns) phase_next=S_EM_NS_GREEN;\n                else if (ask_ew) phase_next=S_EM_EW_GREEN;", "if (ask_ew) phase_next=S_EM_EW_GREEN;\n                else if (ask_ns) phase_next=S_EM_NS_GREEN;"),
    "NS request does not extend its green": ("if (ask_ns) phase_next=S_EM_NS_GREEN;\n                else if (timer", "if (timer"),
    "stuck NS request holds forever": ("timer >= HOLD_LAST) stuck_ns<=1'b1;", "1'b0) stuck_ns<=1'b1;"),
    "stuck EW request holds forever": ("timer >= HOLD_LAST) stuck_ew<=1'b1;", "1'b0) stuck_ew<=1'b1;"),
    "stuck flag never clears": ("if (!sync_ns[1]) stuck_ns<=1'b0;\n            else if", "if"),
    "lamp mismatch still lit": ("ew_green=(ew_lamp==L_GREEN) && !mismatch;", "ew_green=(ew_lamp==L_GREEN);"),
    "lamp fault not latched": ("if (mismatch) lamp_fault<=1'b1;", ""),
    "phase upset not noticed": ("{ns_lamp, ew_lamp} != lamps(phase)", "ns_lamp!=L_RED && ew_lamp!=L_RED"),
    "16-bit timer": ("parameter integer TIMER_WIDTH=32", "parameter integer TIMER_WIDTH=16"),
    "zero-length yellow freezes": ("YELLOW_N = (YELLOW_TICKS < 1) ? 1 : YELLOW_TICKS", "YELLOW_N = YELLOW_TICKS"),
    "same axis twice": ("phase_next=S_ALL_RED; timer_next=0; next_ns_next=1'b0;", "phase_next=S_ALL_RED; timer_next=0; next_ns_next=1'b1;"),
}
with tempfile.TemporaryDirectory() as tmp:
    def run(text):
        Path(tmp, "dut.v").write_text(text)
        subprocess.run(["iverilog", "-g2012", "-s", "tb_traffic_light_fsm", "-o", f"{tmp}/sim",
                        f"{tmp}/dut.v", str(root / "tb/tb_traffic_light_fsm.v")], check=True, stderr=subprocess.DEVNULL)
        return subprocess.run(["vvp", f"{tmp}/sim"], capture_output=True, text=True, timeout=60)
    result = run(source)
    if result.returncode or "PASS:" not in result.stdout:
        sys.exit("FAIL: testbench fails before any mutation\n" + result.stdout)
    for name, (old, new) in mutants.items():
        assert source.count(old) == 1, name
        result = run(source.replace(old, new))
        found = [line for line in result.stdout.splitlines() if "FAIL: " in line]
        if result.returncode == 0 or not found:
            sys.exit(f"FAIL: mutant survived: {name}")
        print(f"CAUGHT {name} -> {found[0][6:]}")
print(f"PASS: {len(mutants)}/{len(mutants)} mutants caught")
PY
