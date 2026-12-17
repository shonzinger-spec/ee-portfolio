# Intersection traffic-light FSM with emergency preemption

## In plain words

**How can a traffic light handle an emergency request without giving both roads green?**

1. The controller records which direction has priority and counts how long the current lights have been active.
2. A request for the other road sends the active direction through yellow and then an interval when both roads are red.
3. The test checks the lamp outputs at every transition. Even simultaneous requests must leave only one road with permission to move.

**[Open the interactive 3D view and traces ↗](https://shonzinger-spec.github.io/ee-portfolio/#50)** · [View the testbench script](scripts/waveform.sh)

Left and right signals show the north–south and east–west outputs at the same instant.

[![Traffic signal preemption · Signal · Time (ns)](../docs/motion/50.gif)](https://shonzinger-spec.github.io/ee-portfolio/#50)

**Reading the results**

Select an emergency input and note when it changes. Compare the two green outputs and the phase signal at that point. The testbench checks the transition sequence as well as whether the requested direction eventually gets service.

## Implementation

Synthesizable Verilog FSM for a two-axis intersection. It uses distinct registered North-South and East-West lamp states, counter-driven green/yellow/all-red intervals, and emergency requests that transfer right-of-way only through yellow and all-red buffers. A deterministic priority rule selects North-South when both emergency requests arrive at an all-red decision.

Run `./scripts/run_tests.sh` and `./tests/negative_gate.sh` with Icarus Verilog. This educational simulation is not a field-deployable traffic controller or safety-certified system. Timer values are demonstration parameters, not recommended signal timing.

## Simulation output

![Waveform](docs/img/waveform.png)

Regenerate with `./scripts/waveform.sh` (Icarus Verilog, Python 3, matplotlib).
