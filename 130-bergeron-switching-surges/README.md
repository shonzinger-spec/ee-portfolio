# 130 — Bergeron Switching Surge Simulator

## In plain words

**Why can the far end of a line see a larger voltage than the source applies?**

1. The model closes a breaker at a chosen point on an AC waveform. The resulting voltage change travels down the line with a finite delay.
2. At the remote end, part of the wave reflects. The arriving and reflected waves add together before the reflection travels back.
3. Compare the first remote peak across closing angles. Its timing reveals travel delay, and its height shows the effect of wave overlap.

**[Open the interactive 3D view and traces ↗](https://shonzinger-spec.github.io/ee-portfolio/#130)** · [View the source data](output/)

Endpoint markers compare source and remote voltages on the transmission line.

[![Switching surges · Source A and Remote A · Time (s)](../docs/motion/130.gif)](https://shonzinger-spec.github.io/ee-portfolio/#130)

**Reading the results**

Choose a closing angle and compare the first change at the source with the first change at the remote end. Repeating the comparison at a different angle separates the effect of switching time from the line’s propagation delay.

## Implementation

An educational numerical model of switching a 500 kV AC source onto a distributed-parameter line. It uses the Bergeron method of characteristics: incident and reflected voltage waves travel with a finite line delay, reflect at a remote open/resistive termination, and return through a Thevenin source boundary. It exports three-phase voltage traces for selectable breaker closing angles.

> **Not an EMTP replacement or insulation-coordination tool.** The model is lossless and uncoupled by phase; it omits nonlinear equipment and many effects required for real switching studies.

## Simulation output

![Surge plot](output/90deg/surge_plot.svg)

## Run

Python 3.10+ and NumPy are required.

```sh
python -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
python -m bergeron --scenario examples/close_at_90deg.json --output output/90deg
python -m unittest discover -s tests -v
```

The CLI writes a JSON surge summary, CSV waveform trace, and SVG plot. The example uses a 300 km, 1 ms one-way line delay; its `dt` is selected to divide the delay exactly. Run `python -m bergeron --help` for options. See [model notes](docs/model.md), [verification results](docs/verification.log), and [Opus review handoff](OPUS_REVIEW_REQUIRED.md).

## References

- H. W. Dommel, “Digital Computer Solution of Electromagnetic Transients in Single- and Multiphase Networks,” *IEEE Transactions on Power Apparatus and Systems*, 1969, DOI: <https://doi.org/10.1109/TPAS.1969.292459>.
- EMTP Theory Book, section on Bergeron line models: <https://www.emtp.org/>

The references establish background only; this project does not claim method validation against EMTP or any insulation standard.
