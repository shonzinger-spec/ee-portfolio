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
    'wrong field polynomial': ('bch15_7_decoder.v', "aa=aa^5'h13",
        "aa=aa^5'h19"),
    'errors not corrected': ('bch15_7_decoder.v', 'fixed_word[i]=~codeword_in[i]',
        'fixed_word[i]=codeword_in[i]'),
    'positions searched backwards': ('bch15_7_decoder.v', 'z=gf_pow_alpha(-i)',
        'z=gf_pow_alpha(i)'),
    'single errors not located': ('bch15_7_decoder.v', 'if(s1!=0) l1=s1;',
        'if(s1!=0) l1=0;'),
    'first locator term wrong': ('bch15_7_decoder.v', 'gf_mul(gf_mul(s3,s2)^gf_mul(s1,s4),gf_inv(det))',
        'gf_mul(gf_mul(s3,s2),gf_inv(det))'),
    'second locator term wrong': ('bch15_7_decoder.v', 'gf_mul(gf_mul(s2,s4)^gf_mul(s3,s3),gf_inv(det))',
        'gf_mul(gf_mul(s2,s4),gf_inv(det))'),
    'failure never reported': ('bch15_7_decoder.v', 'decode_fail=(check1!=0',
        "decode_fail=1'b0&&(check1!=0"),
    'failure check ignores one syndrome': ('bch15_7_decoder.v', 'check2!=0 || check3!=0 || ',
        'check2!=0 || '),
    'failure check uses the received word': ('bch15_7_decoder.v', 'if(fixed_word[i]) begin',
        'if(codeword_in[i]) begin'),
    'count wrong': ('bch15_7_decoder.v', 'corrected_count=roots;',
        "corrected_count={1'b0,roots[0]};"),
    'first syndrome output wrong': ('bch15_7_decoder.v', 'syndrome1=s1;',
        'syndrome1=s2;'),
    'third syndrome output wrong': ('bch15_7_decoder.v', 'syndrome3=s3;',
        'syndrome3=s1;'),
    'fourth syndrome output wrong': ('bch15_7_decoder.v', 'syndrome4=s4;',
        'syndrome4=s2;'),
    'encoder uses another polynomial': ('bch15_7_encoder.v', "8'hD1",
        "8'hD3"),
    'encoder takes bits in the wrong order': ('bch15_7_encoder.v', 'rest[7]^message[k]',
        'rest[7]^message[6-k]'),
    'encoder swaps message and checks': ('bch15_7_encoder.v', 'codeword={message,rest};',
        'codeword={rest,message};'),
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
