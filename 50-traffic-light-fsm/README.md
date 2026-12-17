# Intersection traffic-light FSM with emergency preemption

## In plain words

An emergency request can arrive while an intersection is serving the other direction. This state machine coordinates the change by tracking the active phase and timing the yellow and all-red intervals before a conflicting green can begin.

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
