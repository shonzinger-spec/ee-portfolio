# 126 — ANSI 21 Distance Relay Simulator

## In plain words

**How can a relay estimate whether a fault lies within its assigned stretch of line?**

1. The relay model samples voltage and current over a cycle and extracts the magnitude and phase of their fundamental components.
2. Dividing voltage by current gives apparent impedance. The relay checks where that value falls relative to three configured protection regions.
3. A nearby fault can enter a fast region while a more distant one starts a longer timer. The timing trace shows which region actually completes its delay.

**[Explore the simulation in Signal Lab ↗](https://shonzinger-spec.github.io/ee-portfolio/#126)** · [View the source data](output/)

[![Distance relay zones · Phase A · Time (s)](../docs/motion/126.gif)](https://shonzinger-spec.github.io/ee-portfolio/#126)

**Reading the results**

Switch between the load case and the three fault cases. The current waveform shows the disturbance, while the impedance diagram and zone timers explain the relay decision. Current magnitude alone does not identify the operating zone.

## Implementation

An educational, balanced three-phase waveform simulator for a transmission-line distance relay. It samples phase voltage/current, extracts one-cycle fundamental RMS phasors, computes the phase-A apparent impedance, and applies three forward mho zones with independent time delays.

> **Not for protection or settings work.** This is a reduced synthetic model, not a protection-grade relay, commissioning tool, or standards-compliance demonstration. Have a qualified protection engineer review any real application.

## Simulation output

![Apparent impedance in the zone 2 fault scenario](output/zone2/rx_plot.svg)

## Run

Requires Python 3.10+ and NumPy. From this directory:

```sh
python -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
python -m distance_relay --scenario examples/zone2_fault.json --output output
```

The command writes a JSON trip summary, a CSV phasor/impedance trace, and an R-X plot. The bundled scenarios include a close in fault, a zone 2 fault, a zone 3 backup case, and a load/no-trip case. Run `python -m unittest discover -s tests -v` to exercise the checks.

## Model

The relay uses a nominal-frequency one-cycle cosine Fourier estimator. For a coherent sinusoid sampled at `N` points per cycle, the RMS phasor estimate is

`X = (sqrt(2)/N) * sum(x[k] * exp(-j*2*pi*k/N))`.

Each forward mho zone is a circle in the R-X plane with its diameter from the origin to the configured reach. The innermost containing zone is selected; its timer runs while that zone remains selected. A trip is asserted after the configured delay. The three phase currents and voltages are balanced; the relay decision uses `Va/Ia`.

See [model notes](docs/model.md), [acceptance checks](docs/test-plan.md), and [Opus review handoff](OPUS_REVIEW_REQUIRED.md).

## References

- IEEE Std C37.113, *Guide for Protective Relay Applications to Transmission Lines* — application context and practical protection concerns: <https://standards.ieee.org/ieee/C37.113/10433/>
- SEL-311C product description — an example of commercial line relays offering multiple phase and ground mho/quadrilateral elements: <https://selinc.com/products/311c/>

These references inform terminology and limitations; this simulator does not implement or claim conformance to either document or product.
