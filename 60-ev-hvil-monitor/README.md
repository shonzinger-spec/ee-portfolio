# EV HVIL edge-capture monitor

## In plain words

**How can a controller tell a broken interlock wire from an electrical glitch?**

1. A healthy loop sends a repeating signal. The monitor timestamps each rising and falling edge and checks the interval since the previous one.
2. It rejects pulses that arrive too soon or out of sequence. A valid edge refreshes the timer used to detect a missing signal.
3. Compare a brief noise burst with a disconnected loop. The first can produce rejected edges while the second eventually causes a timeout.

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
