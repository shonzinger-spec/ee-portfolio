# PV MPPT and averaged buck-boost simulator (simulated, open source)

## In plain words

**Why can a shaded solar panel settle on the wrong power peak?**

1. The panel model calculates current at different voltages. Bypass paths around shaded sections can create multiple peaks in the power curve.
2. One tracker nudges the operating point and checks whether power rose. The other uses the local slope to choose a direction. A third version of the first tracker sweeps the whole range when the power changes suddenly.
3. Compare their recovered power with the full curve. A tracker can settle at a nearby peak while another operating point would yield more power.

**[Open the interactive 3D view and traces ↗](https://shonzinger-spec.github.io/ee-portfolio/#20)** · [View the source code](run_comparison.py)

The left panel follows ordinary P&O and the right panel follows P&O with a peak scan.

[![Solar maximum power tracking · P&O and Peak scan · Time (s)](../docs/motion/20.gif)](https://shonzinger-spec.github.io/ee-portfolio/#20)

**Reading the results**

The cloud pattern changes at 4, 8 and 12 seconds. After 4 seconds the ordinary tracker settles on the nearest peak and stays there, while the scanning tracker briefly loses power during its sweep and then finds a higher one.

| Share of the highest peak in the last second of each pattern | P&O | Incremental conductance | P&O with peak scan |
|---|---|---|---|
| 1: even light | 99.8% | 99.8% | 99.8% |
| 2: one shaded section | 80.6% | 80.6% | 99.7% |
| 3: three light levels | 56.6% | 56.7% | 99.6% |
| 4: three light levels | 99.7% | 99.7% | 97.7% |
| Average power over the run (161.2 W available) | 140.4 W | 140.4 W | 153.4 W |

P&O and incremental conductance perform almost the same here. Both climb the slope they start on, so shading traps both. The scan is not always better. The change to pattern 4 moves its power by less than 10%, so no sweep starts and it stays on a peak 2% below the highest.

## Implementation

A single-diode photovoltaic string model feeds an averaged non-inverting buck-boost converter. The string contains series substrings with idealized bypass-diode clamps so nonuniform irradiance creates a changing I-V/P-V curve. Two MPPT update rules, Perturb and Observe (P&O) and Incremental Conductance, adjust a PV voltage reference. The scanning version starts a sweep when power changes by more than 10% between samples, stops once no lower voltage could win, and returns to the best point in small steps; an inner PI action adjusts converter duty while the averaged inductor, input-capacitor, and output-capacitor equations evolve.

## Simulation output

![Comparison](docs/comparison.png)

## Run

```sh
python3 -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
make test
make negative
make run
```

The run generates `docs/comparison.csv` and `docs/comparison.png`; `docs/run.log` records the comparative metrics. This is an educational averaged model with illustrative diode and converter parameters, not a calibrated module model or switching-level design. The shading schedule and plant share the same synthetic assumptions. Do not treat the observed tracking results as proof of field performance.

See [the review record](OPUS_REVIEW_REQUIRED.md) for what was checked.
