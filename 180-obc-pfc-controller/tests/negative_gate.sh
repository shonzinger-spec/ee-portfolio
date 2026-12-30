#!/usr/bin/env bash
# Break one rule at a time and require a testbench check to fail.
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
exec python3 - "$root" <<'PY'
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import os, subprocess, sys, tempfile
root = Path(sys.argv[1])
source = (root / "obc_dual_boost_pfc.sv").read_text()
mutants = {
    "mirrored lane B carrier": ("(carrier_b < duty_b_active_q[14:0])", "((15'h7fff - carrier_q) < duty_b_active_q[14:0])"),
    "lanes in phase": ("carrier_q + 15'h4000", "carrier_q"),
    "lane A duty changes mid-pulse": ("(carrier_q < duty_a_active_q[14:0])", "(carrier_q < duty_a_q15[14:0])"),
    "lane B duty changes mid-pulse": ("(carrier_b < duty_b_active_q[14:0])", "(carrier_b < duty_b_q15[14:0])"),
    "switch may stay on": ("16'd31130", "16'd32767"),
    "lane A windup": ("integrate = (held > at_top) ? held : at_top;", "integrate = sum;"),
    "windup at zero": ("integrate = (held < at_zero) ? held : at_zero;", "integrate = sum;"),
    "small errors lost": ("voltage_i_q30 <= voltage_i_product;", "voltage_i_q30 <= (voltage_i_product >>> 15) <<< 15;"),
    "small current errors lost": ("current_i_b_q30 <= current_i_product_b;", "current_i_b_q30 <= (current_i_product_b >>> 15) <<< 15;"),
    "rounds down only": ("current_p_a_q15 <= (current_p_product_a + 34'sd16384) >>> 15;", "current_p_a_q15 <= current_p_product_a >>> 15;"),
    "voltage integrator off": ("voltage_integral_q <= voltage_integral_next;", ""),
    "lane A integrator off": ("current_integral_a_q <= current_integral_a_next;", ""),
    "bus error reversed": ("$signed({1'b0, bus_reference_latched_q15}) - $signed({1'b0, bus_sample_latched_q15})",
                           "$signed({1'b0, bus_sample_latched_q15}) - $signed({1'b0, bus_reference_latched_q15})"),
    "lane B uses lane A feedforward": ("duty_feedforward_b_latched_q15 <= duty_feedforward_b_q15;", "duty_feedforward_b_latched_q15 <= duty_feedforward_a_q15;"),
    "lane B gain wrong": ("current_error_b_wire * $signed({1'b0, CURRENT_KP_Q15})", "current_error_b_wire * $signed({1'b0, CURRENT_KI_Q15})"),
    "negative half-cycle not rectified": ("? 16'h7fff : -grid_profile_sample_q15)", "? 16'h7fff : grid_profile_sample_q15)"),
    "current request unlimited": ("clamp_command(amplitude_sum, AMPLITUDE_LIMIT)", "clamp_command(amplitude_sum, 16'h7fff)"),
    "error wraps": ("current_error_a_q15 <= sat_signed_q15(current_error_a_wire);", "current_error_a_q15 <= current_error_a_wire[15:0];"),
    "fault not latched": ("if (fault) fault_latched <= 1'b1;", "if (1'b0) fault_latched <= 1'b1;"),
    "present fault cleared": ("if (fault) fault_latched <= 1'b1;\n            else if (!enable)", "if (fault && enable) fault_latched <= 1'b1;\n            else if (!enable)"),
    "fault waits for a clock": ("wire running = enable && !fault && !fault_latched;", "wire running = enable && !fault_latched;"),
    "disable does not stop the lanes": ("wire running = enable && !fault", "wire running = !fault"),
    "integrators survive disable": ("if (!running || timed_out) begin\n                state_q <= ST_IDLE;\n                current_integral_a_q <= 36'sd0;", "if (!running || timed_out) begin\n                state_q <= ST_IDLE;"),
    "no sample time limit": ("wire timed_out = !accepted && (sample_age_q == TIMEOUT_LAST);", "wire timed_out = 1'b0;"),
    "samples do not reset the time limit": ("if (!running || accepted) begin", "if (!running) begin"),
}

def run(text):
    with tempfile.TemporaryDirectory() as tmp:
        Path(tmp, "dut.sv").write_text(text)
        subprocess.run(["iverilog", "-g2012", "-s", "tb_obc_dual_boost_pfc", "-o", f"{tmp}/sim",
                        f"{tmp}/dut.sv", str(root / "tb_obc_dual_boost_pfc.sv")], check=True)
        return subprocess.run(["vvp", f"{tmp}/sim"], capture_output=True, text=True, timeout=300)

result = run(source)
if result.returncode or "PASS:" not in result.stdout:
    sys.exit("FAIL: testbench fails before any mutation\n" + result.stdout)
for name, (old, new) in mutants.items():
    assert source.count(old) == 1, name
with ThreadPoolExecutor(os.cpu_count() or 2) as pool:
    for name, result in zip(mutants, pool.map(lambda name: run(source.replace(*mutants[name])), mutants)):
        found = [line for line in result.stdout.splitlines() if "FAIL: " in line]
        if result.returncode == 0 or not found:
            sys.exit(f"FAIL: mutant survived: {name}")
        print("CAUGHT", name, "->", found[0].split("FAIL: ")[1].split(" at ")[0].strip(), flush=True)
print(f"PASS: {len(mutants)}/{len(mutants)} mutants caught")
PY
