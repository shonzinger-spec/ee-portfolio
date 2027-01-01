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
    'first S-box entry wrong': ('aes_sbox.v', "8'h00: out_byte=8'h63;",
        "8'h00: out_byte=8'h62;"),
    'last S-box entry wrong': ('aes_sbox.v', "8'hff: out_byte=8'h16;",
        "8'hff: out_byte=8'h17;"),
    'middle S-box entry wrong': ('aes_sbox.v', "8'h77: out_byte=8'hf5;",
        "8'h77: out_byte=8'hf4;"),
    'first key addition missing': ('aes128_pipeline.v', 'state_pipe[0]<=plaintext ^ key;',
        'state_pipe[0]<=plaintext;'),
    'ninth round constant wrong': ('aes128_pipeline.v', "9:rcon_value=8'h1b;",
        "9:rcon_value=8'h1a;"),
    'last round mixes columns': ('aes128_pipeline.v', '.FINAL_ROUND(g==9)',
        '.FINAL_ROUND(0)'),
    'one round skips mixing': ('aes128_pipeline.v', '.FINAL_ROUND(g==9)',
        '.FINAL_ROUND(g==9 || g==4)'),
    'gaps ignored': ('aes128_pipeline.v', 'valid_pipe[0]<=in_valid;',
        "valid_pipe[0]<=1'b1;"),
    'result one clock early': ('aes128_pipeline.v', 'assign out_valid=valid_pipe[10];',
        'assign out_valid=valid_pipe[9];'),
    'reset keeps blocks under way': ('aes128_pipeline.v', 'valid_pipe[g+1]<=0; end',
        'valid_pipe[g+1]<=valid_pipe[g]; end'),
    'key out of step with its block': ('aes128_pipeline.v', 'state_pipe[g],key_pipe[g],',
        'state_pipe[g],key_pipe[g==5 ? 4 : g],'),
    'key bytes not rotated': ('aes_key_expand.v', '{w3[23:0],w3[31:24]}',
        'w3'),
    'round constant in the wrong byte': ('aes_key_expand.v', "{rcon,24'h000000}",
        "{24'h000000,rcon}"),
    'key words not chained': ('aes_key_expand.v', 'n2=w2 ^ n1;',
        'n2=w2 ^ w1;'),
    'no reduction when doubling': ('aes_mix_columns.v', "^ 8'h1b",
        "^ 8'h00"),
    'mixing matrix wrong': ('aes_mix_columns.v', 'x0 ^ a0 ^ a1 ^ a2 ^ x3',
        'x0 ^ a0 ^ a1 ^ a2 ^ a3'),
    'second row not shifted': ('aes_shift_rows.v', 'state_in[127:120], state_in[87:80],',
        'state_in[127:120], state_in[119:112],'),
    'round key not added': ('aes_round.v', '(FINAL_ROUND ? shifted : mixed) ^ key_out',
        '(FINAL_ROUND ? shifted : mixed)'),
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
