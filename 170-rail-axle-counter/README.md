# Directional rail axle counter

## In plain words

**How does a rail signal know when the last axle has left a section?**

1. Two sensors at each boundary produce pulses as a wheel passes. Their order tells the logic which direction the axle moved.
2. The circuit filters brief changes and follows each wheel until both sensors are clear again. A wheel that turns back is not counted.
3. An unfinished sequence or a reset can leave the section uncertain even when the count is zero. Inspect the lockout signal as well as the count.

**[Open the interactive 3D view and traces ↗](https://shonzinger-spec.github.io/ee-portfolio/#170)** · [View the testbench script](scripts/waveform.sh)

The four track detectors light up as the entry and exit pulses arrive.

[![Rail axle counter · Signal · Time (ns)](../docs/motion/170.gif)](https://shonzinger-spec.github.io/ee-portfolio/#170)

**Reading the results**

Compare `entry_a` and `entry_b` around one passage, then inspect `count_in` and `occupancy_count`. The trace starts just after a reset: lockout stays on until `verified_clear` states that the section has been checked. It turns on again as soon as a wheel reaches the first sensor, before the count changes.

## Implementation

This synthesizable RTL example uses synchronized, consecutive-sample filters on two sensor pairs at the entry and exit boundaries of a corridor. A full A, A+B, B passage or its reverse counts one axle. The block asserts signal lockout while occupied, while a wheel is on a sensor, during and after reset until the section is verified, or after a fault.

These latch a fault: one sensor pulsing without the other, both sensors of a pair changing at once, a sensor active for too long, a sensor reporting itself unhealthy, an axle leaving an empty section, too many axles, or a disagreement between the occupancy count and the running totals. The totals wrap, so traffic volume does not cause a fault.

## Simulation output

![Waveform](docs/img/waveform.png)

Regenerate with `./scripts/waveform.sh` (Icarus Verilog, Python 3, matplotlib).

## Verify with Icarus Verilog

```sh
./run_tests.sh
tests/negative_gate.sh
```

The testbench exercises both travel directions, wheels that turn back at each point, multiple and simultaneous axles, jitter, long-running traffic, each fault, and a reset with a train inside. It also checks on every clock that the section is never shown clear while a wheel it has seen is inside. The gate breaks 26 rules one at a time.

## Limits

This is a functional RTL exercise. A sensor that has failed without reporting it is noticed only when its partner next pulses alone; if both sensors of a pair fail silently, a train can enter unseen. `section_verified_clear` must come from a trustworthy procedure, and the axle spacing must exceed the sensor spacing. After a wheel reaches a sensor, lockout follows about six clocks later. It omits safety-rated redundancy, sensor analog front ends, diagnostic coverage, protected reset procedures, interlocking communication and railway validation. It is not a certified axle counter or a safety case under IEC 62425.
