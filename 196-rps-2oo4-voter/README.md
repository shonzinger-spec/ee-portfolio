# RPS 2oo4 voter functional example

## In plain words

**How does a four-channel monitor decide whether enough sensors agree to trigger a trip?**

1. The example checks each pressure and flow sample for freshness, validity and plausibility before evaluating the voting rules.
2. The logic looks for the required two votes among four channels and records a trip in a latched state.
3. Compare one abnormal reading with two, then inspect the result after the readings return to normal. The reset conditions are a separate part of the decision.

**[Explore the simulation in Signal Lab ↗](https://shonzinger-spec.github.io/ee-portfolio/#196)** · [View the plotting code](scripts/plot_results.py)

[![Two-out-of-four voting · Pressure 0 and Pressure 1 · Time (ms)](../docs/motion/196.gif)](https://shonzinger-spec.github.io/ee-portfolio/#196)

**Reading the results**

The preview shows two of the four pressure channels. Review the full vote counts, fault flags and latched output together to understand a decision. Two displayed traces alone cannot establish the state of all four inputs.

## Implementation

This is a small, host-buildable C example of four-channel pressure and coolant-flow voting for a reactor protection system (RPS) concept. It demonstrates a fixed-size evaluation function, stale/invalid sample handling, channel plausibility checks, 2oo4 trip thresholds, a latched scram state, and a guarded manual reset.

## Simulation output

**Recreate the plot** · Install the project dependencies and Matplotlib, then run `PYTHONPATH=. python3 scripts/plot_results.py` from this folder.

![Voter trace](docs/img/voter_trace.png)

## Behavior

- Pressure votes when a valid, fresh channel is at or above `pressure_high_trip_raw`.
- Flow votes when a valid, fresh channel is at or below `flow_low_trip_raw`.
- Any two votes in either measurement group latch scram, even when the two channels disagree with each other.
- A fresh channel is considered plausible if at least one other fresh channel is within that group’s configured maximum spread. An isolated channel is marked faulty and still counts as one vote, so a single spike cannot trip the system and two real alarms cannot cancel each other.
- Fewer than two plausible channels in either group latches a degraded-input scram.
- The voter starts in the tripped state.
- Scram remains latched until the manual reset is newly pressed while there are no votes, channel faults, or degraded-input conditions. A reset held from before does nothing.
- Invalid API arguments or configuration latch a configuration/input fault.

Thresholds and spreads are unsigned raw counts with no assumed engineering units. Timestamp age uses unsigned millisecond subtraction, so a timestamp ahead of the caller's clock counts as stale; the caller must supply a consistent monotonic millisecond clock and update timestamps from the same clock domain.

## Build and run

```sh
make test
make negative-gate
make clean
```

The C test executable exercises nominal readings, isolated sensor fault rejection, pressure and flow voting, stale channels, degraded inputs, latching/reset behavior, invalid configuration, and an illustrative 1 ms polling loop. They also cover every combination of seven signal levels on four channels, for pressure and for flow. The negative gate compiles twelve broken versions of the voter and checks that the test suite rejects each one.

## Scope and review status

This is an educational host-side functional example. It has no ADC, actuator, task scheduler, target compiler, hardware-in-the-loop model, safety lifecycle artifacts, independent requirements traceability, or measured execution-time evidence. The polling demonstration checks only the example’s state transition in a host test; it does not establish a 15 ms target response or worst-case execution time. It must not control equipment or be represented as a qualified nuclear RPS implementation.

IEC/IEEE 60880:2026 and MISRA C:2025 are relevant references for future safety-software work ([IEC publication](https://webstore.iec.ch/en/publication/77514), [MISRA C](https://misra.org.uk/misra-c/)), but this source has not been assessed against either publication and claims no compliance. See [the review record](OPUS_REVIEW_REQUIRED.md) for what was checked.
