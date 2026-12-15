#!/usr/bin/env python3
"""Prove the tests reject an intentionally weakened 2oo4 vote threshold."""

from pathlib import Path
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
source = (ROOT / "rps_2oo4.c").read_text(encoding="utf-8")
needle = "if (pressure_count >= 2u) {"
mutant = "if (pressure_count >= 3u) {"
if source.count(needle) != 1:
    raise SystemExit("Could not find the unique pressure vote threshold")

with tempfile.TemporaryDirectory(prefix="rps-2oo4-mutant-") as temporary:
    temp = Path(temporary)
    mutant_source = temp / "rps_2oo4_mutant.c"
    executable = temp / "test_mutant"
    mutant_source.write_text(source.replace(needle, mutant), encoding="utf-8")
    compile_result = subprocess.run(
        ["cc", "-std=c99", "-Wall", "-Wextra", "-Werror", "-pedantic",
         "-I", str(ROOT), str(mutant_source), str(ROOT / "test_rps_2oo4.c"),
         "-o", str(executable)],
        check=False,
    )
    if compile_result.returncode != 0:
        raise SystemExit("Mutant compilation failed")
    test_result = subprocess.run([str(executable)], check=False)
    if test_result.returncode == 0:
        raise SystemExit("Negative gate failed: weakened voter passed tests")
print("Negative gate passed: weakened 2oo4 threshold was rejected")
