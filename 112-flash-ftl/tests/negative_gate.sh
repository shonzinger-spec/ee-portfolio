#!/usr/bin/env bash
# Break one rule at a time and require a test check to fail.
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
exec python3 - "$root" <<'PY'
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import os, shutil, subprocess, sys, tempfile
root = Path(sys.argv[1])
source = (root / "src/ftl.c").read_text()
mutants = {
    "programming can set bits again": ("to[i] &= from[i]", "to[i] = from[i]"),
    "half-written entry written over": ("    f->log_used = (uint16_t)(i + 1u);\n    if (!record_valid(r)) continue;", "    if (!record_valid(r)) continue;\n    f->log_used = (uint16_t)(i + 1u);"),
    "half-written entries believed": ("return r->crc == record_crc(r) && r->physical_block", "return r->physical_block"),
    "half-written log area believed": ("return h->magic == FTL_MAGIC && h->crc == header_crc(h);", "return h->magic == FTL_MAGIC;"),
    "older log area used": ("h->generation > f->generation", "h->generation < f->generation"),
    "current log erased instead of the other": ("unsigned area = (f->log_area + 1u) % FTL_LOG_AREAS, slot", "unsigned area = f->log_area, slot"),
    "log never renewed": ("if (f->log_used >= FTL_LOG_RECORDS) {", "if (f->log_used > FTL_LOG_RECORDS + 1u) {"),
    "wear counts lost when the log is renewed": ("  r.erase_count = f->erase_count[physical];", "  r.erase_count = logical == FTL_NONE ? 0 : f->erase_count[physical];"),
    "wear counts not restored": ("    f->erase_count[r->physical_block] = r->erase_count;", "    ;"),
    "entry written before the data": ("  if (!erase(flash, flash->data[physical]", "  if (!put_record(f, f->log_area, f->log_used++, logical, (uint16_t)physical, crc)) return FTL_POWER_CUT;\n  if (!erase(flash, flash->data[physical]"),
    "other pages of the block lost": ("    memcpy(content, f->flash->data[f->mapping[logical]], sizeof content);\n  }", "  }"),
    "first free block instead of the freshest": ("f->erase_count[p] < f->erase_count[best])) best", "false)) best"),
    "block in use overwritten": ("if (!mapped(f, p) && (best < 0", "if ((best < 0"),
    "resting data never moved": ("  s = ftl_level_wear(f, FTL_WEAR_GAP);", "  s = FTL_OK;"),
    "resting data moved too eagerly": ("<= f->erase_count[f->mapping[resting]] + gap)", "<= f->erase_count[f->mapping[resting]])"),
    "resting data moved to a fresh block": ("f->erase_count[p] > f->erase_count[worn])) worn", "f->erase_count[p] < f->erase_count[worn])) worn"),
    "damaged data returned": ("  if (!intact(f, logical)) return FTL_DATA_DAMAGED;\n  memcpy(out", "  memcpy(out"),
    "damaged data copied with a new checksum": ("    if (!intact(f, logical)) return FTL_DATA_DAMAGED;\n    memcpy(content", "    memcpy(content"),
    "damaged data moved with a new checksum": ("  if (!intact(f, (unsigned)resting)) return FTL_DATA_DAMAGED;\n", ""),
    "missing entry not noticed": ("    if (last && r->sequence != last + 1) gap = true;\n", ""),
    "missing first entry not noticed": ("    if (!last && i) gap = true;\n", ""),
    "chip works without power": ("  if (flash->dead) return 0;\n", ""),
    "log wear not counted": ("h.erase_count = f->log_erases[area] + 1;", "h.erase_count = 1;"),
    "page number not checked": ("if (!f || !out || logical >= FTL_LOGICAL_BLOCKS || page >= FTL_PAGES_PER_BLOCK)", "if (!f || !out || logical >= FTL_LOGICAL_BLOCKS)"),
}
def run(text):
    with tempfile.TemporaryDirectory() as tmp:
        for folder in ("src", "include", "tests"):
            shutil.copytree(root / folder, Path(tmp) / folder)
        (Path(tmp) / "src/ftl.c").write_text(text)
        build = subprocess.run(["cc", "-std=c11", "-O2", "-Iinclude", "src/ftl.c", "tests/test_ftl.c", "-o", "t"], cwd=tmp, capture_output=True, text=True)
        if build.returncode:
            sys.exit("FAIL: does not compile\n" + build.stderr)
        return subprocess.run(["./t"], cwd=tmp, capture_output=True, text=True, timeout=120)
if run(source).returncode:
    sys.exit("FAIL: tests fail before any mutation")
for name, (old, new) in mutants.items():
    assert source.count(old) == 1, name
with ThreadPoolExecutor(max(1, (os.cpu_count() or 2) // 2)) as pool:
    for name, result in zip(mutants, pool.map(lambda m: run(source.replace(*m)), mutants.values())):
        if result.returncode != 1 or "FAIL line" not in result.stdout:
            sys.exit(f"FAIL: mutant not caught by a test: {name}\n{result.stdout}{result.stderr}")
        print("CAUGHT", name, flush=True)
print(f"PASS: {len(mutants)}/{len(mutants)} mutants caught")
PY
