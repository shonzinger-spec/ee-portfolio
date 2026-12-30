# EV OBC dual-boost digital PFC controller

## In plain words

**How does an onboard charger keep two switching stages working from the same measurement?**

1. The circuit accepts a set of digital voltage and current samples and calculates the current the charger should draw at that instant.
2. It compares that request with the two measured currents and calculates the fraction of each cycle that each switch should conduct.
3. Both commands become available together. Count the clocks between sample acceptance and the update to see whether the controller finishes in time.

**[Explore the simulation in Signal Lab ↗](https://shonzinger-spec.github.io/ee-portfolio/#180)** · [View the testbench script](scripts/waveform.sh)

[![Onboard charger power factor correction · Signal · Time (ns)](../docs/motion/180.gif)](https://shonzinger-spec.github.io/ee-portfolio/#180)

**Reading the results**

Compare `sample_valid` with `update_done` to measure the processing delay. At the update, inspect the current reference, the two errors and the duty commands. The traces show controller arithmetic in the testbench, without a physical power converter.

## Implementation

This project is an educational controller written with synthesizable SystemVerilog constructs for two interleaved boost lanes in a single-phase onboard-charger PFC stage. A three-state sample/calculate/commit sequencer latches normalized grid/current/bus measurements, runs the arithmetic in parallel, and commits current references, PI integrators, and duty commands. A shared rectified grid-voltage profile multiplied by a slowly adjusted conductance amplitude creates the sinusoidal current reference. Independent lane current errors feed parallel PI datapaths. The second PWM output uses the same carrier shifted by half a period, so the lanes start half a period apart at every duty.

## Simulation output

![Waveform](docs/img/waveform.png)

Regenerate with `./scripts/waveform.sh` (Icarus Verilog, Python 3, matplotlib).

## Run the self-checking simulation

```sh
make test
```

The testbench compares every update with a separate whole-number reference model, over directed cases and 20,000 random samples. It measures on-time, pulse count and lane spacing at the PWM pins, and checks recovery from limits, latched faults, disable and lost samples. `bash tests/negative_gate.sh` breaks twenty-five rules one at a time and requires a check to fail for each. Icarus Verilog compiles the RTL with `-g2012 -Wall`.

## Signal and numeric contract

- `grid_profile_q15` is a signed normalized grid-voltage envelope. Its magnitude is used so both grid half-cycles produce a positive current reference.
- `current_a_q15` and `current_b_q15` are signed Q1.15 lane-current samples. Negative values indicate wrong polarity relative to the rectified reference and produce a positive tracking error.
- Bus samples/reference, feedforward duties, current reference, conductance amplitude, and duties are unsigned Q1.15 values.
- PI coefficients are Q1.15 parameters. Proportional terms are rounded to the nearest Q1.15 value. Integrators keep the full product, with 15 more fraction bits, and stop where the output reaches its limit. Duty clamps to `[0, DUTY_MAX_Q15]` (95%); conductance amplitude clamps to its parameter limit.
- `sample_ready` is high only in idle when enabled and fault-free. A valid accepted sample is committed after CALC then COMMIT states; `update_done` pulses for one clock.
- `fault` stops both outputs at once and sets `fault_latched`, which clears only while `enable` is low and `fault` is gone.
- `sample_stale` rises, and both lanes shut down, after `SAMPLE_TIMEOUT_CLOCKS` without a sample. The next sample restarts control from cleared integrators.
- PWM outputs compare independent duty commands against a 15-bit carrier, shifted by half a period for lane B. Each lane takes a new duty when its own period starts. The high-frequency PWM carrier is clocked by `clk`; the slower sampled control update is strobed by `sample_valid`.

## Limits

This source demonstrates fixed-point datapath and sequencing only. Icarus simulation passes and Yosys synthesizes the design, but timing and hardware were not checked. It is not a complete OBC/PFC design, validated stable controller, production firmware, or safety-rated hardware. The project does not implement ADC acquisition, line-frequency PLL, bus-voltage/current sensing, deadtime/interlocks, current limits, overvoltage protection, thermal limits, magnetics, a power-stage model, timing closure, device-level switching, or regulatory compliance. PI gains are illustrative and must not be used as charger settings. See the [review record](OPUS_REVIEW_REQUIRED.md) and [verification log](docs/verification.log).
