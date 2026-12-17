# 72 — FPGA TMR single-event-upset simulator

## In plain words

**Can a circuit keep producing the right answer after one internal bit flips?**

1. Three copies of the same logic receive the same input. A test harness deliberately changes a bit in one copy.
2. A voter compares the three outputs bit by bit and passes the value supported by at least two copies.
3. Compare the damaged copy with the voted output. A correct output can hide an internal fault, and two copies failing alike can defeat the vote.

**[Explore the simulation in Signal Lab ↗](https://shonzinger-spec.github.io/ee-portfolio/#72)** · [View the testbench script](scripts/waveform.sh)

[![Triple modular redundancy · Signal · Time (ns)](../docs/motion/72.gif)](https://shonzinger-spec.github.io/ee-portfolio/#72)

**Reading the results**

Select `upset_a` and locate a pulse. At that cycle compare `state_a`, `state_b` and `voted_state`. The example demonstrates what the voter can mask while the other two copies agree, and why checking only the final output can hide an internal error.

## Implementation

A small Verilog triple-modular-redundancy pipeline with a Python/Icarus Verilog fault-injection harness. Three replicas process the same 16-bit stream; a bitwise majority voter feeds back the accepted state to scrub a single diverged replica on the next clock.

## Simulation output

![Waveform](docs/img/waveform.png)

Regenerate with `./scripts/waveform.sh` (Icarus Verilog, Python 3, matplotlib).

## Run

Requires Python 3.10+, Icarus Verilog (`iverilog` and `vvp`), and uses no Python packages.

```sh
python3 -m unittest discover -s tests -v
sh tests/negative_gate.sh
python3 -m tmr.sim --rtl rtl/tmr_pipeline.v --out output
```

The seeded Bernoulli injection run writes a cycle trace and summary. It is a logic-level demonstration; the event probability is chosen for test visibility and is not a radiation cross-section or mission-rate model.

## Limits

The HDL is not synthesized or placed/routed for an aerospace FPGA. Clock-domain behavior, configuration-memory upsets, multi-bit upsets, common-mode faults, voter hardening, timing, power, radiation flux, and device-specific fault data are outside scope. The demonstration does not establish radiation tolerance or flight readiness.
