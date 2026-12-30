#!/usr/bin/env python3
"""Run the deck as written, with the surge reversed, and with one part removed at a time.

Run from any folder: python3 sim/cases.py
"""
from pathlib import Path
import re
import subprocess
import tempfile

DECK = Path(__file__).with_name("defib_protection.cir")


def _drop(*starts):
    def edit(text):
        lines = text.splitlines()
        for start in starts:
            assert sum(line.startswith(start) for line in lines) == 1, start
        return "\n".join(line for line in lines if not line.startswith(starts)) + "\n"
    return edit


def _negative(text):
    assert text.count("IC=4k") == 1
    return text.replace("IC=4k", "IC=-4k")


CASES = {
    "as designed": lambda text: text,
    "surge reversed": _negative,
    "no spark gap": _drop("SGAP ", "BARC "),
    "no first clamps": _drop("D1 ", "D2 "),
    "no second clamps": _drop("D3 ", "D4 "),
    "no clamps": _drop("D1 ", "D2 ", "D3 ", "D4 "),
}


def run(text):
    """Simulate one deck and return its measurements by name."""
    with tempfile.TemporaryDirectory() as tmp:
        (Path(tmp) / "results").mkdir()
        (Path(tmp) / "deck.cir").write_text(text)
        done = subprocess.run(["ngspice", "-b", "deck.cir"], cwd=tmp, capture_output=True, text=True, timeout=60)
    log = done.stdout + done.stderr
    if done.returncode or re.search(r"Error|aborted|failed", log):
        raise RuntimeError(log)
    return {name: float(value) for name, value in re.findall(r"^(\w+)\s+=\s+([-+0-9.eE]+)", log, re.M)}


def run_case(name, text=None):
    return run(CASES[name](DECK.read_text() if text is None else text))


def peak(result, node):
    """Largest magnitude at a node over both analyses."""
    return max(abs(value) for name, value in result.items()
               if name.endswith((f"max_{node}", f"min_{node}")))


if __name__ == "__main__":
    print(f"{'case':<18}{'surge V':>9}{'at 10 us':>10}{'clamp V':>9}{'amp V':>9}{'isolation resistor J':>22}")
    for name in CASES:
        r = run_case(name)
        print(f"{name:<18}{peak(r, 'surge'):>9.1f}{r['surge_10us']:>10.1f}{peak(r, 'clamp1'):>9.2f}"
              f"{peak(r, 'amp'):>9.3f}{r['riso_energy']:>22.5f}")
