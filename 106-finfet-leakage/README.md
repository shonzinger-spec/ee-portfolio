# Sub-10-nm FinFET leakage profiler

## In plain words

**Where does current leak through a tiny transistor when it should be off?**

1. The model sweeps channel length and temperature. It estimates current from carriers crossing a barrier, tunneling through it and passing through the gate insulation.
2. The three contributions are added at each operating point.
3. Compare the component curves before interpreting the total. The dominant leakage path can change as the channel shrinks or the temperature rises.

**[Open the interactive 3D view and traces ↗](https://shonzinger-spec.github.io/ee-portfolio/#106)** · [View the source data](output/leakage_sweep.csv)

Gate width along the fin follows the selected channel length. Color tracks leakage within the temperature case.

[![FinFET leakage · Total leakage · Length(nm)](../docs/motion/106.gif)](https://shonzinger-spec.github.io/ee-portfolio/#106)

**Reading the results**

Choose a temperature and follow the total leakage as the channel gets shorter. Then inspect the separate current columns in the sweep table. They help distinguish a temperature-sensitive contribution from a change associated with the tunneling model.

## Implementation

A compact Python sweep tool that separates thermionic subthreshold current, source-to-drain WKB tunneling, and high-k gate direct-tunneling proxy current. It varies channel length and temperature, writes a CSV and JSON summary, and plots static leakage power.

```bash
python -m pip install -r requirements.txt
MPLCONFIGDIR=/tmp/finfet-mpl PYTHONPATH=. python -m finfet_leakage --input examples/device.json --output output
MPLCONFIGDIR=/tmp/finfet-mpl PYTHONPATH=. pytest -q
bash tests/negative_gate.sh
```

The default sweep covers 4–9 nm and 250–400 K. Prefactors, barriers, and geometry in the sample are illustrative and not fitted to a foundry process. Read [the model and limitations](docs/model.md). This is not TCAD, compact-model qualification, or power signoff. **Opus review is required before this is considered verified.**

## Simulation output

![Leakage profile](output/leakage_profile.png)
