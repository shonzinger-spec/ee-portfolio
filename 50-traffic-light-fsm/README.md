# Intersection traffic-light FSM with emergency preemption

**[Explore the simulation in Signal Lab ↗](https://shonzinger-spec.github.io/ee-portfolio/#50)**

[![Traffic signal preemption · Signal · Time (ns)](../docs/motion/50.gif)](https://shonzinger-spec.github.io/ee-portfolio/#50)

Synthesizable Verilog FSM for a two-axis intersection. It uses distinct registered North-South and East-West lamp states, counter-driven green/yellow/all-red intervals, and emergency requests that transfer right-of-way only through yellow and all-red buffers. A deterministic priority rule selects North-South when both emergency requests arrive at an all-red decision.

Run `./scripts/run_tests.sh` and `./tests/negative_gate.sh` with Icarus Verilog. This educational simulation is not a field-deployable traffic controller or safety-certified system. Timer values are demonstration parameters, not recommended signal timing.

## Simulation output

![Waveform](docs/img/waveform.png)

Regenerate with `./scripts/waveform.sh` (Icarus Verilog, Python 3, matplotlib).
