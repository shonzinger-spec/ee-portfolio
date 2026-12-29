#!/usr/bin/env bash
# Remove one check at a time and require a test assertion to fail.
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
exec python3 - "$root" <<'PY'
from pathlib import Path
import os, subprocess, sys, tempfile
root = Path(sys.argv[1])
source = (root / "src/bootverify.c").read_text()
mutants = {
    "signature result ignored": ("BV_HEADER_SIZE) == 1\n                     ? BV_OK : BV_BAD_SIGNATURE", "BV_HEADER_SIZE) == 1\n                     ? BV_OK : BV_OK"),
    "header read twice": ("check_signature(header, b +", "check_signature(b, b +"),
    "salt length not enforced": ("RSA_PSS_SALTLEN_DIGEST", "RSA_PSS_SALTLEN_AUTO"),
    "small keys allowed": (" || EVP_PKEY_get_bits(key) < MIN_RSA_BITS", ""),
    "payload digest ignored": ("? BV_OK : BV_BAD_DIGEST", "? BV_OK : BV_OK"),
    "rollback allowed": ("m->version < p->min_version", "m->version + 1 < p->min_version"),
    "load below region allowed": (" || m->load_address < p->region_start", ""),
    "image past region allowed": (" || image_end > region_end", ""),
    "address wrap allowed": ("\n        || image_end > (uint64_t)UINT32_MAX + 1u", ""),
    "entry before image allowed": ("m->entry_address < m->load_address || ", ""),
    "entry past image allowed": (" || m->entry_address >= image_end", ""),
    "trailing data allowed": ("n != BV_HEADER_SIZE +", "n < BV_HEADER_SIZE +"),
    "empty payload allowed": ("m.payload_length == 0 || ", ""),
    "reserved flags ignored": (" || be16(b + 6) != 0", ""),
}
env = dict(os.environ, EXTRA_CFLAGS="-w")
def run(text, folder):
    path = Path(folder) / "mutant.c"
    path.write_text(text)
    return subprocess.run(["bash", str(root / "scripts/run_tests.sh"), str(path)], env=env, capture_output=True, text=True)
with tempfile.TemporaryDirectory() as tmp:
    baseline = run(source, tmp)
    if baseline.returncode:
        sys.exit("FAIL: tests fail before any mutation\n" + baseline.stderr)
    for name, (old, new) in mutants.items():
        assert source.count(old) == 1, name
        result = run(source.replace(old, new), tmp)
        if result.returncode == 0 or "ssertion" not in result.stderr:
            sys.exit(f"FAIL: mutant not caught by an assertion: {name}\n{result.stderr}")
        print("CAUGHT", name)
print(f"PASS: {len(mutants)}/{len(mutants)} mutants caught")
PY
