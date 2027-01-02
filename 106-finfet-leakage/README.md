# Sub-10-nm FinFET leakage profiler

## In plain words

**Where does current leak through a tiny transistor when it should be off?**

1. The model sweeps channel length and temperature. It estimates current from carriers crossing a barrier, tunneling through it and passing through the gate insulation. A shorter channel has a lower and thinner barrier.
2. The three contributions are added at each operating point.
3. Compare the component curves before interpreting the total. The dominant leakage path can change as the channel shrinks or the temperature rises.

**[Open the interactive 3D view and traces ↗](https://shonzinger-spec.github.io/ee-portfolio/#106)** · [View the source data](output/leakage_sweep.csv)

Gate width along the fin follows the selected channel length. Color tracks the logarithm of leakage within the temperature case.

[![FinFET leakage · Total leakage · Length(nm)](../docs/motion/106.gif)](https://shonzinger-spec.github.io/ee-portfolio/#106)

**Reading the results**

Choose a temperature and follow the total leakage as the channel gets shorter. Then inspect the separate current columns in the sweep table. They show which path matters. In the example:

| Channel at 300 K | Leakage per µm of gate width | Main path | Gate voltage for a tenfold change |
|---|---|---|---|
| 5 nm | 99,000 nA | Through the barrier | 224 mV |
| 7 nm | 285 nA | Through the barrier | 124 mV |
| 9 nm | 1.3 nA | Through the barrier | 85 mV |
| 12 nm | 0.03 nA | Through the gate insulation | 67 mV |
| 14 nm | 0.02 nA | Through the gate insulation | 64 mV |

An ideal transistor needs 60 mV. At 400 K and 11 nm or more, most of the current goes over the barrier instead.

## Implementation

A compact Python sweep tool that separates current over the barrier, source-to-drain tunneling (WKB), and tunneling through the high-k gate insulation. It varies channel length and temperature, writes a CSV and JSON summary, and plots the leakage.

```bash
python -m pip install -r requirements.txt
MPLCONFIGDIR=/tmp/finfet-mpl PYTHONPATH=. python -m finfet_leakage --input examples/device.json --output output
MPLCONFIGDIR=/tmp/finfet-mpl PYTHONPATH=. pytest -q
bash tests/negative_gate.sh   # breaks 20 rules one at a time
```

The default sweep covers 5–14 nm and 250–400 K; lengths above 10 nm are there for comparison. Barriers and geometry in the sample are illustrative and not fitted to a foundry process. This is not TCAD, compact-model qualification, or power signoff. See the [model notes](docs/model.md), [review record](OPUS_REVIEW_REQUIRED.md) and [verification log](docs/verification.log).

## Simulation output

![Leakage profile](output/leakage_profile.png)
