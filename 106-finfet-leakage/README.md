# Sub-10-nm FinFET leakage profiler

**[Explore the simulation in Signal Lab ↗](https://shonzinger-spec.github.io/ee-portfolio/#106)**

[![FinFET leakage · Total leakage · Length(nm)](../docs/motion/106.gif)](https://shonzinger-spec.github.io/ee-portfolio/#106)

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
