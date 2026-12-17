# Pipelined 8-bit RISC core

## In plain words

A pipelined processor works on several instructions at once. If one instruction needs a result that the previous one has yet to produce, the processor must forward the value or pause. A taken branch also invalidates work already in progress.

**[Explore the simulation in Signal Lab ↗](https://shonzinger-spec.github.io/ee-portfolio/#42)** · [View the testbench script](scripts/waveform.sh)

[![RISC pipeline timing · Signal · Time (ns)](../docs/motion/42.gif)](https://shonzinger-spec.github.io/ee-portfolio/#42)

**Reading the results**

Select the stall signal, note the clock cycle and switch to the program counter at the same position. Then check `branch_taken`. The testbench checks whether instructions on the abandoned path accidentally write a result.

## Implementation

A synthesizable, small Harvard-style 8-bit processor with five pipeline stages (IF/ID/EX/MEM/WB), an explicit 16-bit instruction format, combinational ALU, register file, byte data memory, forwarding, load-use interlock, and EX-stage branch flush. The included Icarus Verilog testbench checks all ALU operations, dependent writes, store/load, one-cycle load-use stall, wrong-path store suppression, and program halt.

Run `./scripts/run_tests.sh` (Icarus Verilog required). The instruction set and implementation limits are in `docs/isa.md`. This educational RTL is not a production CPU, security boundary, or validated timing-closed design.

## Simulation output

![Waveform](docs/img/waveform.png)

Regenerate with `./scripts/waveform.sh` (Icarus Verilog, Python 3, matplotlib).
