# Directional rail axle counter

## In plain words

**How does a rail signal know when the last axle has left a section?**

1. Two sensors at each boundary produce pulses as a wheel passes. Their order tells the logic which direction the axle moved.
2. The circuit filters brief changes, accepts complete sequences and updates a count of axles still inside.
3. An unfinished sequence can leave the section uncertain even when the count is zero. Inspect the lockout signal as well as the count.

**[Open the interactive 3D view and traces ↗](https://shonzinger-spec.github.io/ee-portfolio/#170)** · [View the testbench script](scripts/waveform.sh)

The four track detectors light up as the entry and exit pulses arrive.

[![Rail axle counter · Signal · Time (ns)](../docs/motion/170.gif)](https://shonzinger-spec.github.io/ee-portfolio/#170)

**Reading the results**

Compare `entry_a` and `entry_b` around one passage, then inspect `count_in` and `occupancy_count`. The lockout signal can become active before a count is complete, which is why a zero count alone cannot establish that the corridor is clear.

## Implementation

This synthesizable RTL example uses synchronized, consecutive-sample filters on two sensor pairs at the entry and exit boundaries of a corridor. Ordered A/B and B/A sensor transitions count axles entering and leaving. The block asserts signal lockout while occupied, during an incomplete sensor sequence, during reset, or after a fault. Ambiguous sequences, timeouts, underflow and configured-capacity overflow latch a fault and keep lockout asserted.

## Simulation output

![Waveform](docs/img/waveform.png)

Regenerate with `./scripts/waveform.sh` (Icarus Verilog, Python 3, matplotlib).

## Verify with Icarus Verilog

```sh
./run_tests.sh
tests/negative_gate.sh
```

The testbench exercises both travel directions, multiple axles, a short jitter pulse, an incomplete sequence, underflow, overflow and occupancy lockout.

## Limits

This is a functional RTL exercise. It omits safety-rated redundancy, sensor analog front ends, diagnostic coverage, protected reset procedures, interlocking communication and railway validation. It is not a certified axle counter or a safety case under IEC 62425.
