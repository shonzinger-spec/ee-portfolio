#!/usr/bin/env bash
# Break one rule at a time and require a testbench check to fail.
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
exec python3 - "$root" <<'PY'
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import os, shutil, subprocess, sys, tempfile
root = Path(sys.argv[1])
mutants = {
    'starts on a busy bus': ('i2c_master_tx.v', 'if (start && bus_free)',
        'if (start)'),
    'starts whenever both lines are high': ('i2c_master_tx.v', 'wire bus_free = !transfer && free_timer >= limit;',
        'wire bus_free = scl_in && sda_in;'),
    'no gap after a STOP': ('i2c_master_tx.v', '!transfer && free_timer >= limit;',
        '!transfer;'),
    'restart ignores a message under way': ('i2c_master_tx.v', 'transfer <= 1; free_timer <= 0; start_seen',
        'transfer <= 0; free_timer <= 0; start_seen'),
    'lost arbitration not noticed': ('i2c_master_tx.v', '!sda_low && !sda_in) begin',
        "1'b0) begin"),
    'loser keeps driving': ('i2c_master_tx.v', 'arb_lost <= 1; busy <= 0; scl_low <= 0; sda_low <= 0; state <= S_IDLE;',
        'arb_lost <= 1; busy <= 0; scl_low <= 1; sda_low <= 0; state <= S_IDLE;'),
    'clock not shared with a faster master': ('i2c_master_tx.v', 'else if (high_seen && (half_over || !scl_in)) begin',
        'else if (high_seen && scl_in && half_over) begin'),
    'stretched clock ignored': ('i2c_master_tx.v', 'if (!scl_in && !high_seen) timer <= 0;',
        ''),
    'start not shared': ('i2c_master_tx.v', 'if (half_over || !scl_in) begin\n                    scl_low <= 1; timer',
        'if (half_over) begin\n                    scl_low <= 1; timer'),
    'acknowledge always reported': ('i2c_master_tx.v', 'acked <= !sda_in;',
        'acked <= 1;'),
    'no acknowledge clock': ('i2c_master_tx.v', 'localparam [3:0] ACK_SLOT=8, STOP_SLOT=9;',
        'localparam [3:0] ACK_SLOT=15, STOP_SLOT=8;'),
    'bits sent in the wrong order': ('i2c_master_tx.v', "shift_reg <= {shift_reg[6:0], 1'b0};",
        "shift_reg <= {1'b0, shift_reg[7:1]};"),
    'data changes as the clock falls': ('i2c_master_tx.v', 'if (timer == (limit >> 1))',
        'if (timer == 0)'),
    'no smallest half period': ('i2c_master_tx.v', "(half_period < 16'd8) ? 16'd7 : half_period - 1'b1",
        'half_period - (half_period != 0)'),
    'half period one clock short': ('i2c_master_tx.v', "16'd7 : half_period - 1'b1;",
        "16'd7 : half_period - 2'd2;"),
    'no STOP': ('i2c_master_tx.v', 'sda_low <= (slot == STOP_SLOT) || (slot != ACK_SLOT && !shift_reg[7]);',
        'sda_low <= slot < ACK_SLOT && !shift_reg[7];'),
    'done without a STOP': ('i2c_master_tx.v', 'S_RELEASE: if (bus_stop) begin',
        "S_RELEASE: if (1'b1) begin"),
}
def run(file=None, text=None):
    with tempfile.TemporaryDirectory() as tmp:
        for folder in ("rtl", "tb", "tests", "scripts"):
            shutil.copytree(root / folder, Path(tmp) / folder)
        if file:
            (Path(tmp) / "rtl" / file).write_text(text)
        return subprocess.run(["sh", "scripts/run_tests.sh"], cwd=tmp, capture_output=True, text=True)
result = run()
if result.returncode:
    sys.exit("FAIL: tests fail before any mutation\n" + result.stdout + result.stderr)
changed = {}
for name, (file, old, new) in mutants.items():
    source = (root / "rtl" / file).read_text()
    assert source.count(old) == 1, name
    changed[name] = file, source.replace(old, new)
with ThreadPoolExecutor(os.cpu_count() or 1) as pool:
    for name, result in zip(mutants, pool.map(lambda name: run(*changed[name]), mutants)):
        output = result.stdout + result.stderr
        # A compile error is not a catch: a testbench check has to report the fault.
        if result.returncode == 0 or not ("FATAL" in output or "FAILED" in output) or "error:" in output:
            sys.exit(f"FAIL: mutant not caught by a test: {name}\n{output}")
        print("CAUGHT", name, flush=True)
print(f"PASS: {len(mutants)}/{len(mutants)} mutants caught")
PY
