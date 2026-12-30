#!/usr/bin/env bash
# Break one part of the deck at a time and require a test assertion to fail.
set -euo pipefail
root=$(cd "$(dirname "$0")/.." && pwd)
command -v ngspice >/dev/null || { echo "ERROR: ngspice not found" >&2; exit 1; }
exec python3 - "$root" <<'PY'
from pathlib import Path
import shutil, subprocess, sys, tempfile
root = Path(sys.argv[1])
source = (root / "sim/defib_protection.cir").read_text()
mutants = {
    "gap never fires": ("VT=335.5 VH=314.5", "VT=33550 VH=314.5"),
    "gap clamps instead of collapsing": ("max(V(ARC)-20,0)/2+min(V(ARC)+20,0)/2", "max(V(ARC)-650,0)/2+min(V(ARC)+650,0)/2"),
    "gap works for one polarity only": ("V=abs(V(SURGE))", "V=V(SURGE)"),
    "smaller capacitor": ("45u IC", "4.5u IC"),
    "40 V surge": ("IC=4k", "IC=40"),
    "isolation resistor shorted": ("CLAMP1 100k", "CLAMP1 1"),
    "positive first clamp missing": ("D1 CLAMP1 HI CLAMP\n", ""),
    "negative first clamp missing": ("D2 LO CLAMP1 CLAMP\n", ""),
    "positive second clamp missing": ("D3 AMP HI CLAMP\n", ""),
    "negative second clamp missing": ("D4 LO AMP CLAMP\n", ""),
    "clamp reversed": ("D3 AMP HI CLAMP", "D3 HI AMP CLAMP"),
    "clamp supply too high": ("VHI HI 0 5.6", "VHI HI 0 7.6"),
}
with tempfile.TemporaryDirectory() as tmp:
    for folder in ("sim", "tests"):
        shutil.copytree(root / folder, Path(tmp) / folder, ignore=shutil.ignore_patterns("__pycache__"))
    def run(text, name=""):
        (Path(tmp) / "sim/defib_protection.cir").write_text(text)
        # Removing a clamp must not be confused with cases.py failing to find it.
        code = (root / "sim/cases.py").read_text()
        if name == "40 V surge":
            code = code.replace("IC=4k", "IC=40").replace("IC=-4k", "IC=-40")
        if "missing" in name:
            code = code.replace("assert sum(line.startswith(start) for line in lines) == 1, start", "pass")
        (Path(tmp) / "sim/cases.py").write_text(code)
        return subprocess.run([sys.executable, "-B", "-m", "pytest", "-qx", "-p", "no:cacheprovider", "tests"],
                              cwd=tmp, capture_output=True, text=True)
    result = run(source)
    if result.returncode or "skipped" in result.stdout:
        sys.exit("FAIL: tests fail before any mutation\n" + result.stdout)
    for name, (old, new) in mutants.items():
        assert source.count(old) == 1, name
        result = run(source.replace(old, new), name)
        if result.returncode != 1 or "\nFAILED " not in result.stdout or "\nERROR " in result.stdout:
            sys.exit(f"FAIL: mutant not caught by a test: {name}\n{result.stdout}")
        print("CAUGHT", name, "->", [l for l in result.stdout.splitlines() if l.startswith("FAILED")][0].split("::")[1][:90])
print(f"PASS: {len(mutants)}/{len(mutants)} mutants caught")
PY
