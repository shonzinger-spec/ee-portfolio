# Pipelined 8-bit RISC core

## In plain words

**How can a processor keep working when one instruction needs another’s unfinished result?**

1. Consider a load followed by an addition that uses the loaded byte. The processor decodes the addition while the load is still in progress.
2. Control logic checks the register numbers. It forwards a ready result directly or pauses the dependent instruction for a cycle if memory has yet to return the byte.
3. The test checks the final value as well as the stall. A pipeline can appear busy while quietly using stale data.

**[Explore the simulation in Signal Lab ↗](https://shonzinger-spec.github.io/ee-portfolio/#42)** · [View the testbench script](scripts/waveform.sh)

[![RISC pipeline timing · Signal · Time (ns)](../docs/motion/42.gif)](https://shonzinger-spec.github.io/ee-portfolio/#42)

**Reading the results**

Select the stall signal, note the clock cycle and switch to the program counter at the same position. Then check `branch_taken`. The testbench checks whether instructions on the abandoned path accidentally write a result.

## Implementation

A synthesizable, small Harvard-style 8-bit processor with five pipeline stages (IF/ID/EX/MEM/WB), an explicit 16-bit instruction format, combinational ALU, register file, byte data memory, forwarding, load-use interlock, and EX-stage branch flush. The included Icarus Verilog testbench checks all ALU operations, dependent writes, store/load, one-cycle load-use stall, wrong-path store suppression, and program halt. It also runs 1,000 random programs and compares registers, memory and clock counts with a separate model.

Run `./scripts/run_tests.sh` (Icarus Verilog and Python 3 required). `bash tests/negative_gate.sh` breaks twenty-one rules one at a time and requires a check to fail for each. The instruction set and implementation limits are in `docs/isa.md`. This educational RTL is not a production CPU, security boundary, or validated timing-closed design. See the [review record](OPUS_REVIEW_REQUIRED.md) and [verification log](docs/verification.log).

## Simulation output

![Waveform](docs/img/waveform.png)

Regenerate with `./scripts/waveform.sh` (Icarus Verilog, Python 3, matplotlib).
