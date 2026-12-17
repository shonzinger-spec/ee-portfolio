# PV MPPT and averaged buck-boost simulator (simulated, open source)

## In plain words

A solar panel’s best operating voltage moves as sunlight changes. This experiment puts two tracking algorithms on the same simulated array and converter. One perturbs the operating point and watches power, while the other estimates the slope of the power curve.

**[Open the interactive 3D view and traces ↗](https://shonzinger-spec.github.io/ee-portfolio/#20)** · [View the source code](run_comparison.py)

The left and right panels change color with simulated power from each tracking algorithm.

[![Solar maximum power tracking · P&O and Incremental · Time (s)](../docs/motion/20.gif)](https://shonzinger-spec.github.io/ee-portfolio/#20)

**Reading the results**

Zoom in where the power changes abruptly. Compare how quickly each tracker settles and how much it oscillates afterward. Two trackers can reach the same peak yet deliver different amounts of energy over the full run.

## Implementation

A single-diode photovoltaic string model feeds an averaged non-inverting buck-boost converter. The string contains series substrings with idealized bypass-diode clamps so nonuniform irradiance creates a changing I-V/P-V curve. Two MPPT update rules, Perturb and Observe (P&O) and Incremental Conductance, adjust a PV voltage reference; an inner PI action adjusts converter duty while the averaged inductor, input-capacitor, and output-capacitor equations evolve.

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

Read [OPUS_REVIEW_REQUIRED.md](OPUS_REVIEW_REQUIRED.md) before relying on any numerical or control claim; independent review is pending.
