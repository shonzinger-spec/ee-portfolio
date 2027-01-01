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

Verilog RTL for a fully unrolled, 15-stage CORDIC rotation engine. A 16-bit unsigned turn phase is reduced by quadrant, rotated using signed add/subtract and arithmetic shifts, then rounded and limited to signed Q1.15 sine and cosine outputs. The atan table is stored as binary-angle constants; no runtime multiplier or trigonometric function is used in RTL.

Run `./scripts/run_tests.sh` with Icarus Verilog. The tests check all 65,536 angles, the exact 16-clock latency, gaps in the input, and reset. The largest error is 2.5 steps of 1/32,768, and the average error is zero. `bash tests/negative_gate.sh` breaks sixteen rules one at a time and requires a check to fail for each. `docs/design.md` records format and numeric bounds.

This educational RTL synthesizes in Yosys. Timing and silicon have not been checked. See the [review record](OPUS_REVIEW_REQUIRED.md) and [verification log](docs/verification.log).

## Simulation output

![Waveform](docs/img/waveform.png)

Regenerate with `./scripts/waveform.sh` (Icarus Verilog, Python 3, matplotlib).
