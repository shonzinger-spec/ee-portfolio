# 136 — Pump Safety State-Machine Template

## In plain words

**How should a simulated pump respond when a sensor stops updating?**

1. The controller receives pressure readings, bubble and leak signals, timestamps and a watchdog status.
2. It checks whether the inputs are recent, mutually consistent and within the modeled operating conditions before allowing the run state to continue.
3. A fault can latch the shutdown state. Inspect the motor and clamp commands after the fault clears to see why a fresh reading alone cannot restart the model.

**[Open the interactive 3D view and traces ↗](https://shonzinger-spec.github.io/ee-portfolio/#136)** · [View the plotting code](scripts/plot_results.py)

The two indicators follow pressure sensor counts on the simulated fluid line.

[![Dialysis pump state machine · Pressure A and Pressure B · Time (s)](../docs/motion/136.gif)](https://shonzinger-spec.github.io/ee-portfolio/#136)

**Reading the results**

Follow the two pressure channels and compare them with the state and output traces below. A change in state can also come from a bubble, leak or stale input, so the pressure graph alone cannot explain every transition.

## Implementation

A hardware-independent C11 control template for a simulated peristaltic pump. It uses explicit `IDLE`, `RUN`, and latched `SAFE_SHUTDOWN` states; checks two bubble sensors, two pressure transducers, a leak input, sensor freshness, external watchdog health, and pressure-channel agreement; and forces motor-off/clamp-closed outputs on a fault. Starting and resetting each need a new request, so an input that is stuck on cannot do either.

> **Not medical firmware.** This host model has no real pump driver, clamp actuator, clinical pressure thresholds, hardware watchdog, validated timing path, IEC 62304 lifecycle evidence, or MISRA compliance assessment. Never connect it to a patient or medical equipment.

## Simulation output

**Recreate the plot** · Install the project dependencies and Matplotlib, then run `PYTHONPATH=. python3 scripts/plot_results.py` from this folder.

![Pump state trace](docs/img/pump_state_trace.png)

## Build and run

```sh
make test
make sanitize
```

The default compiler flags enable C11, strict warnings, and `-Werror`. `make sanitize` uses AddressSanitizer and UndefinedBehaviorSanitizer when the compiler supports them. All pressure values are abstract 12-bit ADC counts, not clinical units or validated alarm limits.

See [state and risk notes](docs/model.md), [verification evidence](docs/verification.log), [hazard analysis](docs/risk_analysis.md), and [review record](OPUS_REVIEW_REQUIRED.md).
