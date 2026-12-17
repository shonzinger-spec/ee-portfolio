# Pipelined 16-bit CORDIC sine/cosine engine

## In plain words

**How can digital hardware rotate a vector using shifts and additions?**

1. The circuit maps the requested angle into a quadrant it can handle and starts with a vector and a remaining angle.
2. Each stage makes a smaller clockwise or counterclockwise turn. Shifting the coordinates supplies the scaled terms needed for each update.
3. After 15 stages the output coordinates approximate the desired rotation. Compare them with the ideal coordinates to see the effect of finite precision.

**[Explore the simulation in Signal Lab ↗](https://shonzinger-spec.github.io/ee-portfolio/#44)** · [View the testbench script](scripts/waveform.sh)

[![CORDIC sine and cosine · Signal · Time (ns)](../docs/motion/44.gif)](https://shonzinger-spec.github.io/ee-portfolio/#44)

**Reading the results**

Compare the input phase and valid signals against the output timing in the full waveform. The initial wait is pipeline latency. Once the pipeline fills, the spacing between accepted inputs determines how frequently new results appear.

## Implementation

Verilog RTL for a fully unrolled, 15-stage CORDIC rotation engine. A 16-bit unsigned turn phase is reduced by quadrant, rotated using signed add/subtract and arithmetic shifts, then saturated to signed Q1.15 sine and cosine outputs. The atan table is stored as binary-angle constants; no runtime multiplier or trigonometric function is used in RTL.

Run `./scripts/run_tests.sh` with Icarus Verilog. The testbench checks axes, quadrants, representative angles, valid latency, and back-to-back throughput against a testbench-only real-valued reference. `docs/design.md` records format and numeric bounds.

This is synthesizable educational RTL; no synthesis, timing closure, or silicon validation has been performed here.

## Simulation output

![Waveform](docs/img/waveform.png)

Regenerate with `./scripts/waveform.sh` (Icarus Verilog, Python 3, matplotlib).
