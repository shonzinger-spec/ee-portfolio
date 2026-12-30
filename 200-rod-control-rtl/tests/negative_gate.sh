#!/usr/bin/env bash
# Break one rule at a time and require a testbench check to fail.
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
exec python3 - "$root" <<'PY'
from pathlib import Path
import subprocess, sys, tempfile
root = Path(sys.argv[1])
source = (root / "rod_control_guard.v").read_text()
echo_bad = "                    end else begin\n                        mismatch_fault[seq_channel] <= 1'b1;"
mutants = {
    "echo mismatch ignored": (echo_bad, echo_bad.replace("1'b1", "mismatch_fault[seq_channel]")),
    "stuck-on echo ignored": ("& ~agreed_command) != {CMD_WIDTH{1'b0}}", "& ~agreed_command) != {CMD_WIDTH{1'b0}} && 1'b0"),
    "overcurrent ignored": ("<= CURRENT_LIMIT) begin", "<= CURRENT_LIMIT || 1'b1) begin"),
    "current limit excluded": ("<= CURRENT_LIMIT) begin", "< CURRENT_LIMIT) begin"),
    "default limit cannot trip": ("{CURRENT_WIDTH{1'b1}} >> 1", "{CURRENT_WIDTH{1'b1}}"),
    "missing echo ignored": ("if (echo_age[seq_channel] >= ECHO_TIMEOUT - 1)", "if (1'b0)"),
    "timeout one clock late": (">= ECHO_TIMEOUT - 1", ">= ECHO_TIMEOUT"),
    "command change restarts the age": ("                if (active_command_valid) begin\n", "                if (command_valid) echo_age[seq_channel] <= 16'd0;\n                else if (active_command_valid) begin\n"),
    "echoes judged immediately": ("&& settle_count == 16'd0", "&& 1'b1"),
    "settling one clock short": ("settle_count <= settle_count - 16'd1;", "settle_count <= settle_count == 16'd2 ? 16'd0 : settle_count - 16'd1;"),
    "echoes never judged after a repeat": ("command_valid && command_in != agreed_command", "command_valid"),
    "stuck-on before a command ignored": ("echo_valid[seq_channel] && settle", "echo_valid[seq_channel] && active_command_valid && settle"),
    "copy disagreement ignored": ("if (stored_command[seq_channel*CMD_WIDTH +: CMD_WIDTH] != agreed_command)", "if (1'b0)"),
    "copy one trusted without a vote": ("    assign fault_interrupt", "    always @* agreed_command = stored_command[CMD_WIDTH +: CMD_WIDTH];\n    assign fault_interrupt"),
    "mismatch does not isolate": ("!mismatch_fault[comb_channel]", "1'b1"),
    "short does not isolate": ("!short_fault[comb_channel]", "1'b1"),
    "timeout does not isolate": ("!timeout_fault[comb_channel]", "1'b1"),
    "mismatch interrupt missing": ("(|mismatch_fault) | ", ""),
    "short interrupt missing": (" | (|short_fault)", ""),
    "timeout interrupt missing": (" | (|timeout_fault)", ""),
    "second command not loaded": ("else if (load) q <= d;", "else if (load && q == 0) q <= d;"),
    "isolated channel keeps its command": ("        channel_command = {(4*CMD_WIDTH){1'b0}};", "        channel_command = stored_command;"),
}
with tempfile.TemporaryDirectory() as tmp:
    def run(text):
        Path(tmp, "dut.v").write_text(text)
        subprocess.run(["iverilog", "-g2012", "-s", "tb_rod_control_guard", "-o", f"{tmp}/sim",
                        f"{tmp}/dut.v", str(root / "tb_rod_control_guard.v")], check=True)
        return subprocess.run(["vvp", f"{tmp}/sim"], capture_output=True, text=True, timeout=30)
    result = run(source)
    if result.returncode or "PASS:" not in result.stdout:
        sys.exit("FAIL: testbench fails before any mutation")
    for name, (old, new) in mutants.items():
        assert source.count(old) == 1, name
        if name.startswith("copy one trusted"):
            start = source.index("    // Three of four copies"); end = source.index("    assign fault_interrupt")
            text = source[:start] + new.split("    assign")[0] + source[end:]
        else:
            text = source.replace(old, new)
        result = run(text)
        if result.returncode == 0 or "FAIL: " not in result.stdout:
            sys.exit(f"FAIL: mutant survived: {name}")
        print(f"CAUGHT {name} -> {[l for l in result.stdout.splitlines() if 'FAIL: ' in l][0][6:]}")
print(f"PASS: {len(mutants)}/{len(mutants)} mutants caught")
PY
