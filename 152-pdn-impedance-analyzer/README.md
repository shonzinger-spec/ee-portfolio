# PDN impedance analyzer (Prompt 152)

## In plain words

A board can have plenty of total capacitance and still present a high impedance at particular frequencies. Each capacitor also has resistance and inductance, so its contribution changes as frequency rises and interacts with the other branches.

**[Explore the simulation in Signal Lab ↗](https://shonzinger-spec.github.io/ee-portfolio/#152)** · [View the source data](output/)

[![Power distribution impedance · Impedance · Frequency(Hz)](../docs/motion/152.gif)](https://shonzinger-spec.github.io/ee-portfolio/#152)

**Reading the results**

Look for local peaks between low-impedance regions. The branch columns in the frequency sweep show which capacitors are effective on either side of a peak. The lumped model omits board geometry and distributed current paths.

## Implementation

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
