"""Negative gate: main.py's checks must fail when any one safeguard in
rtl/spi_master.v breaks.

Each mutant string-replaces exactly one line of a temp copy of
spi_master.v (sample-edge polarity, wrong bit launched/shifted per CPHA,
wrong idle level at finish, ss_n never asserted, early finish, prescaler
off by one, rx never captured) and re-runs the full check list against
the rebuilt sim.  A mutant is CAUGHT only if at least one check FAILs; a
compile error or crash is reported separately and does not count.

    python3 tools/negative_gate.py
"""

from __future__ import annotations

import shutil
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import main  # noqa: E402

RTL = (Path(__file__).resolve().parents[1] / "rtl" / "spi_master.v").read_text()

MUTANTS = [
    ("M1", "sample-edge polarity inverted",
     "wire sample_edge = cpha ? (hc[0] == 1) : (hc[0] == 0);",
     "wire sample_edge = cpha ? (hc[0] == 0) : (hc[0] == 1);"),
    ("M2", "CPHA=1 launches wrong bit (tsr[6] instead of tsr[7])",
     "mosi <= tsr[7];",
     "mosi <= tsr[6];"),
    ("M3", "CPHA=0 shifts wrong bit (tsr[7] instead of tsr[6])",
     "mosi <= tsr[6];",
     "mosi <= tsr[7];"),
    ("M4", "idle level at finish wrong (~cpol)",
     "sclk  <= cpol;        // return to idle level",
     "sclk  <= ~cpol;       // return to idle level"),
    ("M5", "ss_n never asserted",
     "ss_n <= 0;",
     "ss_n <= 1;"),
    ("M6", "finish one half-cycle early (hc==14)",
     "if (hc == 15) state <= FIN;",
     "if (hc == 14) state <= FIN;"),
    ("M7", "prescaler reload off by one (div instead of div+1 period)",
     "                        hcnt <= div;\n                        sclk <= ~sclk;",
     "                        hcnt <= div - 1;\n                        sclk <= ~sclk;"),
    ("M8", "rx never captured in FIN",
     "rx    <= rr;",
     "rx    <= 8'h00;"),
]


def run_with_rtl(rtl_text: str):
    tmp = Path(tempfile.mkdtemp(prefix="spi43_mut_"))
    try:
        (tmp / "spi_master.v").write_text(rtl_text)
        results, _metrics, _ok = main.run_checks(make_plots=False,
                                                rtl_dir=tmp)
        return [cid for cid, ok in results if not ok], None
    except Exception as exc:  # noqa: BLE001 - a crash IS a result here
        return None, f"{type(exc).__name__}: {exc}"
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def main_gate():
    print("SPI master 43 - negative gate (each mutant breaks one line of "
          "rtl/spi_master.v)")
    baseline, crash = run_with_rtl(RTL)
    if crash or baseline:
        print(f"baseline: {'crashed: ' + crash if crash else 'FAILING '
              + ', '.join(baseline)}")
        return 1
    print("baseline: all checks pass")
    caught = 0
    for mutant_id, description, old, new in MUTANTS:
        assert RTL.count(old) == 1, f"pattern not unique: {old!r}"
        failed, crash = run_with_rtl(RTL.replace(old, new))
        if crash:
            print(f"  {mutant_id:<4s} {description:<46s} {'CRASHED':<11s} "
                  f"{crash}")
            continue
        verdict = "caught" if failed else "NOT CAUGHT"
        caught += bool(failed)
        print(f"  {mutant_id:<4s} {description:<46s} {verdict:<11s} "
              f"failing: {', '.join(failed) if failed else '-'}")
    print(f"\n{caught}/{len(MUTANTS)} mutants caught")
    return 0 if caught == len(MUTANTS) else 1


if __name__ == "__main__":
    sys.exit(main_gate())
