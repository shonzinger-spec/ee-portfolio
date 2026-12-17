# EV HVIL edge-capture monitor

## In plain words

A high-voltage interlock monitor receives a repeating sequence of edges. Electrical interference can add extra transitions, while a broken loop can stop them altogether. The firmware checks the timing and order of edges before accepting them as evidence of continuity.

**[Explore the simulation in Signal Lab ↗](https://shonzinger-spec.github.io/ee-portfolio/#60)** · [View the source data](output/hvil_sim.csv)

[![High-voltage interlock timing · Accepted and Rejected · Time (µs)](../docs/motion/60.gif)](https://shonzinger-spec.github.io/ee-portfolio/#60)

**Reading the results**

The preview counts accepted and rejected edges in the reference capture. The firmware tests exercise additional cases, including interference and missing transitions. Compare those results with the state trace to see when the monitor changes its decision.

## Implementation

Prompt 60: a host-testable embedded C monitor for a simulated 1 kHz high-voltage interlock loop. It qualifies alternating input-capture edges within a configured half-period window, rejects short/irregular EMI-like glitches, and reports a missing waveform as a break after a configured 3 ms timeout. In the 500 us-tick demo the waveform's last edge is at 10000 us (`sim/hvil_sim.c`) and the state becomes BROKEN at 13500 us, a 3.5 ms detection, below the 10 ms requirement (`docs/verification.log`).

This is educational firmware logic using a host compiler and synthetic timestamps. It is not safety-certified, tied to a specific MCU, or suitable for a real vehicle without platform integration and independent safety engineering.

## Simulation output

**Recreate the plot** · Install the project dependencies and Matplotlib, then run `PYTHONPATH=. python3 scripts/plot_results.py` from this folder.

![Hvil state trace](docs/img/hvil_state_trace.png)

## Build and run

```sh
make test
make sim
./tests/negative_gate.sh
```

`make sim` writes the state trace to `output/hvil_sim.csv`. See [design notes](docs/model.md), [verification log](docs/verification.log), and the [Opus review checklist](OPUS_REVIEW_REQUIRED.md).
