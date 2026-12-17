# PDN impedance analyzer (Prompt 152)

**[Explore the simulation in Signal Lab ↗](https://shonzinger-spec.github.io/ee-portfolio/#152)**

[![Power distribution impedance · Impedance · Frequency(Hz)](../docs/motion/152.gif)](https://shonzinger-spec.github.io/ee-portfolio/#152)

A small Python frequency-domain screening tool for a lumped decoupling network. Each capacitor is represented by its ESR, ESL, mounting loop inductance and parallel population count. A simplified plane branch uses plane loss, plane loop inductance, and interplane capacitance. Branch admittances are summed to produce total impedance from 1 kHz through 1 GHz.

## Simulation output

![Impedance](output/demo/impedance.svg)

## Run

```sh
python -m pip install -r requirements.txt
python -m pdn --out output/demo
python -m pytest
```

The demo writes a CSV sweep, a JSON summary, and an SVG plot with sampled anti-resonance candidates highlighted. `--out` selects the output directory.

## Interpretation

The example stackup, capacitor values, and target impedance are illustrative synthetic inputs, not measured board data. A local maximum is reported only when it has at least 1 dB prominence over its adjacent samples. The target line is user-configurable and is not a standards limit. See [`docs/model.md`](docs/model.md) for equations and limitations.
