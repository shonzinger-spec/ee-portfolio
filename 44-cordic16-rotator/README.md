# Pipelined 16-bit CORDIC sine/cosine engine

**[Explore the simulation in Signal Lab ↗](https://shonzinger-spec.github.io/ee-portfolio/#44)**

[![CORDIC sine and cosine · Signal · Time (ns)](../docs/motion/44.gif)](https://shonzinger-spec.github.io/ee-portfolio/#44)

Verilog RTL for a fully unrolled, 15-stage CORDIC rotation engine. A 16-bit unsigned turn phase is reduced by quadrant, rotated using signed add/subtract and arithmetic shifts, then saturated to signed Q1.15 sine and cosine outputs. The atan table is stored as binary-angle constants; no runtime multiplier or trigonometric function is used in RTL.

Run `./scripts/run_tests.sh` with Icarus Verilog. The testbench checks axes, quadrants, representative angles, valid latency, and back-to-back throughput against a testbench-only real-valued reference. `docs/design.md` records format and numeric bounds.

This is synthesizable educational RTL; no synthesis, timing closure, or silicon validation has been performed here.

## Simulation output

![Waveform](docs/img/waveform.png)

Regenerate with `./scripts/waveform.sh` (Icarus Verilog, Python 3, matplotlib).
