# Four-axis FPGA stepper pulse interpolator

## In plain words

**How can four motors finish a move together when each needs a different pulse count?**

1. The hardware takes the largest requested step count as the length of a shared sequence of ticks.
2. On each tick an accumulator for each axis adds that axis’s requested distance. Crossing the common threshold emits a step and keeps the remainder.
3. Count each output’s pulses when the move finishes. A short axis should spread its fewer steps across the move instead of finishing early and waiting.

**[Open the interactive 3D view and traces ↗](https://shonzinger-spec.github.io/ee-portfolio/#210)** · [View the testbench script](scripts/waveform.sh)

The marker advances one unit per rising edge on each of the X, Y and Z step outputs. Counts are unsigned.

[![Stepper pulse interpolation · Signal · Time (ns)](../docs/motion/210.gif)](https://shonzinger-spec.github.io/ee-portfolio/#210)

**Reading the results**

Compare `master_tick` with the individual step outputs. Count the pulses on a slower axis and check their spacing before `done` rises. The direction bits carry the sign of each requested displacement separately from the pulse count.

## Implementation

Verilog-2001 RTL for synchronized integer X/Y/Z/A step commands. A signed delta vector is accepted as one command; the largest absolute component sets the master-tick count. Four independent error accumulators distribute the remaining pulses with integer Bresenham/DDA interpolation. Each axis receives exactly the absolute requested count, while the accumulator remainder stays below the major-axis length.

## Simulation output

![Waveform](docs/img/waveform.png)

Regenerate with `./scripts/waveform.sh` (Icarus Verilog, Python 3, matplotlib).

## Build and simulate

Requires Icarus Verilog (`iverilog`, `vvp`). From this directory:

```sh
make test
```

The testbench checks Verilog-2001 compilation, mixed-sign four-axis pulse counts, signed-minimum magnitude, zero moves, busy-start rejection, step-high pulse width, master-tick spacing, and illegal period rejection.

## Command interface

- Hold the signed `dx/dy/dz/da` vector and `tick_period_cycles` stable around the rising edge where `start` is sampled high while `ready` is high.
- `ready` is high whenever no command is active. A nonzero accepted command sets `busy`, latches directions and magnitudes, then starts its first master tick after `tick_period_cycles` clocks.
- A master tick occurs every `tick_period_cycles` clocks. On a tick, each axis adds its magnitude to its accumulator; if the sum reaches the major-axis length, that axis emits a step pulse and subtracts the major length.
- `STEP_HIGH_CYCLES` is a compile-time parameter. `tick_period_cycles` must be at least `STEP_HIGH_CYCLES + 1`; otherwise one-cycle `command_error` is asserted and no motion starts. This guarantees at least one low clock between pulses on the same axis.
- Direction is registered at command acceptance and remains unchanged until the next accepted nonzero command. It is available for the full first tick interval before a step edge.
- `done` is a one-clock strobe after the final step pulse has returned low. `busy` remains asserted during the last pulse tail. A zero vector completes immediately without pulses. A `start` while busy is ignored.
- Reset is active-low asynchronous. All other inputs and outputs use the `clk` domain.

## Limits

The RTL is a pulse scheduler, not a complete motion controller. It has no acceleration/jerk planner, limit switches, homing, position counter, asynchronous input synchronizer, enable/fault handling, emergency stop, drive timing characterization, or safety function. Pulse widths and direction setup are expressed in clock cycles, not validated against a specific driver. Icarus elaboration and behavioral simulation do not prove synthesis quality, maximum clock rate, FPGA timing closure, pin integrity, motor motion, geometric accuracy under missed steps, or safety. See `OPUS_REVIEW_REQUIRED.md` before using this as portfolio evidence.
