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
    'instruction after HALT runs': ('risc8.v', ' && !(ifid_valid && dec_halt);',
        ';'),
    'fetch continues after HALT': ('risc8.v', 'if (ifid_valid && dec_halt) fetch_stopped <= 1;',
        ''),
    'no forwarding to the first input': ('hazard_unit.v', "exmem_rd == idex_rs1) forward_a = 2'b10;",
        "exmem_rd == idex_rs1) forward_a = 2'b00;"),
    'no forwarding to the second input': ('hazard_unit.v', "exmem_rd == idex_rs2) forward_b = 2'b10;",
        "exmem_rd == idex_rs2) forward_b = 2'b00;"),
    'older result not forwarded to the first input': ('hazard_unit.v', "memwb_rd == idex_rs1) forward_a = 2'b01;",
        "memwb_rd == idex_rs1) forward_a = 2'b00;"),
    'older result not forwarded to the second input': ('hazard_unit.v', "memwb_rd == idex_rs2) forward_b = 2'b01;",
        "memwb_rd == idex_rs2) forward_b = 2'b00;"),
    'older result wins over newer': ('hazard_unit.v', 'if (exmem_reg_write && exmem_rd != 0 && exmem_rd == idex_rs1)',
        'if (exmem_reg_write && exmem_rd != 0 && exmem_rd == idex_rs1 && !(memwb_reg_write && memwb_rd == idex_rs1))'),
    'register zero forwarded': ('hazard_unit.v', 'if (exmem_reg_write && exmem_rd != 0 && exmem_rd == idex_rs2)',
        'if (exmem_reg_write && exmem_rd == idex_rs2)'),
    'no pause after a load, first input': ('hazard_unit.v', '(ifid_uses_rs1 && idex_rd == ifid_rs1) || ',
        ''),
    'no pause after a load, second input': ('hazard_unit.v', ' || (ifid_uses_rs2 && idex_rd == ifid_rs2)',
        ''),
    'needless pause': ('hazard_unit.v', '(ifid_uses_rs2 && idex_rd == ifid_rs2)',
        '(idex_rd == ifid_rs2)'),
    'register being written read too early': ('risc8.v', 'memwb_rd != 0 && memwb_rd == hazard_rs2\n',
        "1'b0\n"),
    'register zero writable': ('risc8.v', 'if (memwb_valid && memwb_reg_write && memwb_rd != 0) regs',
        'if (memwb_valid && memwb_reg_write) regs'),
    'store uses stale data': ('risc8.v', 'exmem_store_data <= ex_b_reg;',
        'exmem_store_data <= idex_b;'),
    'branch ignores newer values': ('risc8.v', '(ex_a == ex_b_reg);',
        '(idex_a == idex_b);'),
    'branches only forward': ('risc8.v', "branch_target = idex_pc + 8'd1 + idex_imm;",
        "branch_target = idex_pc + 8'd1 + {2'b00, idex_imm[5:0]};"),
    'first instruction after a branch runs': ('risc8.v', '                ifid_valid <= 0;\n                idex_valid <= 0;\n',
        '                ifid_valid <= 0;\n                idex_valid <= ifid_valid;\n'),
    'second instruction after a branch runs': ('risc8.v', '                ifid_valid <= 0;\n                idex_valid <= 0;\n',
        '                idex_valid <= 0;\n'),
    'skipped HALT stops the processor': ('risc8.v', 'idex_valid <= 0;\n                fetch_stopped <= 0;',
        'idex_valid <= 0;\n                if (ifid_valid && dec_halt) fetch_stopped <= 1;'),
    'subtract adds': ('alu.v', "4'h2: y = a - b;",
        "4'h2: y = a + b;"),
    'constants not signed': ('risc8.v', '{{2{ifid_instr[5]}}, ifid_instr[5:0]}',
        "{2'b00, ifid_instr[5:0]}"),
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
