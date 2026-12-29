from __future__ import annotations

import argparse
import csv
import random
import re
import shutil
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Cycle:
    data: int
    upset_lane: int | None = None
    upset_mask: int = 0


def make_stimulus(count: int = 48, seed: int = 72026, inject: bool = True,
                  event_probability: float = 0.12) -> list[Cycle]:
    if count < 1 or not 0 <= event_probability <= 1:
        raise ValueError("count must be positive and event_probability must be in [0, 1]")
    data_rng = random.Random(seed)
    upset_rng = random.Random(seed ^ 0x51E)
    stimulus = []
    for _ in range(count):
        lane, mask = None, 0
        if inject and upset_rng.random() < event_probability:
            lane = upset_rng.randrange(3)
            mask = 1 << upset_rng.randrange(16)
        stimulus.append(Cycle(data_rng.randrange(0, 1 << 16), lane, mask))
    return stimulus


def every_single_upset(seed: int = 72026) -> list[Cycle]:
    """One upset per cycle, covering each of the 48 replica/bit combinations once."""
    rng = random.Random(seed)
    return [Cycle(rng.randrange(1 << 16), lane, 1 << bit) for lane in range(3) for bit in range(16)]


def expected_trace(stimulus: list[Cycle]) -> list[int]:
    d1 = d2 = d3 = state = 0
    expected = []
    for c in stimulus:
        state = (state + d3) & 0xFFFF
        d1, d2, d3 = c.data, d1, d2
        expected.append(state)
    return expected


def make_testbench(stimulus: list[Cycle], fault_case: str = "scheduled") -> str:
    lines = ["`timescale 1ns/1ps", "module tb;", "reg clk=0; always #5 clk=~clk;", "reg rst=1; reg [15:0] data_in=0;",
             "reg [15:0] upset_a=0, upset_b=0, upset_c=0;", "wire [15:0] state_a,state_b,state_c,voted_state;",
             "tmr_pipeline dut(.clk(clk),.rst(rst),.data_in(data_in),.upset_a(upset_a),.upset_b(upset_b),.upset_c(upset_c),.state_a(state_a),.state_b(state_b),.state_c(state_c),.voted_state(voted_state));",
             "initial begin", "@(negedge clk); rst=0;"]
    expected = expected_trace(stimulus)
    for i, c in enumerate(stimulus):
        lines += [f"data_in=16'h{c.data:04x};"]
        if c.upset_lane is not None and fault_case == "scheduled":
            lane = "abc"[c.upset_lane]
            lines += [f"upset_{lane}=16'h{c.upset_mask:04x};"]
        elif fault_case == "double" and i == 10:
            lines += ["upset_a=16'h0001; upset_b=16'h0001;"]
        elif fault_case == "double_different_bits" and i == 10:
            lines += ["upset_a=16'h0001; upset_b=16'h0100;"]
        else:
            lines += ["upset_a=0; upset_b=0; upset_c=0;"]
        lines += ["@(posedge clk); #1;",
                  f"$display(\"ROW {i} {expected[i]:04x} %04h %04h %04h %04h\",voted_state,state_a,state_b,state_c);",
                  "@(negedge clk);", "upset_a=0; upset_b=0; upset_c=0;"]
    lines += ["$display(\"SIM_DONE\"); $finish;", "end", "endmodule"]
    return "\n".join(lines) + "\n"


def run_simulation(rtl: Path, stimulus: list[Cycle], iverilog: str = "iverilog", vvp: str = "vvp",
                   fault_case: str = "scheduled") -> list[dict[str, int]]:
    iv = shutil.which(iverilog) or (iverilog if Path(iverilog).exists() else None)
    vp = shutil.which(vvp) or (vvp if Path(vvp).exists() else None)
    if not iv or not vp:
        raise FileNotFoundError("Icarus Verilog tools not found (need iverilog and vvp)")
    with tempfile.TemporaryDirectory(prefix="tmr-seu-") as td:
        temp = Path(td)
        tb = temp / "tb.v"; exe = temp / "sim.out"
        tb.write_text(make_testbench(stimulus, fault_case))
        compile_run = subprocess.run([iv, "-g2012", "-s", "tb", "-o", str(exe), str(rtl), str(tb)],
                                     capture_output=True, text=True)
        if compile_run.returncode:
            raise RuntimeError(f"iverilog compilation failed:\n{compile_run.stderr}")
        sim = subprocess.run([vp, str(exe)], capture_output=True, text=True)
        if sim.returncode or "SIM_DONE" not in sim.stdout:
            raise RuntimeError(f"vvp simulation failed:\n{sim.stdout}\n{sim.stderr}")
        rows=[]
        for line in sim.stdout.splitlines():
            m = re.fullmatch(r"ROW (\d+) ([0-9a-fA-F]{4}) ([0-9a-fA-F]{4}) ([0-9a-fA-F]{4}) ([0-9a-fA-F]{4}) ([0-9a-fA-F]{4})", line.strip())
            if m:
                cycle, expected, voted, a, b, c = m.groups()
                rows.append(dict(cycle=int(cycle), expected=int(expected,16), voted=int(voted,16),
                                 state_a=int(a,16), state_b=int(b,16), state_c=int(c,16)))
        if len(rows) != len(stimulus):
            raise RuntimeError(f"expected {len(stimulus)} output rows, parsed {len(rows)}")
        return rows


def run_project(out: Path, rtl: Path, iverilog: str = "iverilog", vvp: str = "vvp") -> dict[str, int]:
    stimulus = make_stimulus()
    rows = run_simulation(rtl, stimulus, iverilog, vvp)
    mismatches = sum(row["voted"] != row["expected"] for row in rows)
    corrupted = sum(sum(row[f"state_{lane}"] != row["expected"] for lane in "abc") for row in rows)
    summary = {"seed": 72026, "per_cycle_seu_probability": 0.12, "cycles": len(rows),
               "single_replica_seu_events": sum(c.upset_lane is not None for c in stimulus),
               "voted_output_mismatches": mismatches, "replica_cycle_divergences": corrupted}
    out.mkdir(parents=True, exist_ok=True)
    with (out / "trace.csv").open("w", newline="") as f:
        w=csv.DictWriter(f, fieldnames=rows[0].keys()); w.writeheader(); w.writerows(rows)
    (out / "summary.csv").write_text("metric,value\n" + "".join(f"{k},{v}\n" for k,v in summary.items()))
    return summary


def main() -> None:
    p=argparse.ArgumentParser(description="Run a deterministic TMR SEU fault-injection demonstration.")
    p.add_argument("--rtl",type=Path,default=Path("rtl/tmr_pipeline.v")); p.add_argument("--out",type=Path,default=Path("output"))
    p.add_argument("--iverilog",default="iverilog"); p.add_argument("--vvp",default="vvp")
    args=p.parse_args(); result=run_project(args.out,args.rtl,args.iverilog,args.vvp)
    for k,v in result.items(): print(f"{k}: {v}")

if __name__ == "__main__": main()
