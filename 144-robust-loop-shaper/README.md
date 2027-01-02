# Robust loop-shaping controller design

## In plain words

**Can one controller keep an actuator stable as its resonant frequency changes?**

1. The study creates several versions of a flexible actuator and evaluates candidate controllers across a range of frequencies.
2. It scores each candidate by its worst weighted response across the simulated variations, then checks stability and margins. The winner is tried again on 500 random plants.
3. Inspect the least favorable case alongside the nominal one. Strong performance at the nominal resonance can conceal a large response at a nearby frequency.

**[Explore the simulation in Signal Lab ↗](https://shonzinger-spec.github.io/ee-portfolio/#144)** · [View the source data](output/design/nominal_step.csv)

[![Robust loop shaping · Nominal response · Time (s)](../docs/motion/144.gif)](https://shonzinger-spec.github.io/ee-portfolio/#144)

**Reading the results**

The step response shows the nominal behavior. Check the sensitivity curves and stability margins for the other plants before judging the design. The search covers the modeled variations and sampled frequencies only.

| Worst over 33 plants | Result | Required |
|---|---|---|
| Phase margin | 66° | at least 45° |
| Gain margin | 14 dB | at least 6 dB |
| Sensitivity peak | 1.45 | at most 2 |
| Crossover | 2.6 to 3.1 rad/s | 2.6 to 6 rad/s |
| Time to settle within 2% | 1.2 s | |

The controller is almost a pure integrator with a filter at 7.5 rad/s. The filter keeps the first resonance, at 30 rad/s, well below the level where it could become unstable.

## Implementation

This simulated, open-source project tunes a compact integral controller with one zero and one filter pole for a synthetic flexible-mode actuator. It searches a parameterized controller family against a sampled-frequency minimax weighted sensitivity objective over a finite set of plant variations, then reports closed-loop poles, crossover, phase/gain margins, peak sensitivity, weighted norm, and step response. It names every requirement that is missed.

```bash
python -m pip install -r requirements.txt
python -m loopshape --scenario examples/flexible_actuator.json --output output/design
python -m pytest -q
bash tests/negative_gate.sh   # breaks 21 rules one at a time
```

The result is an educational robust loop-shaping demonstration. The optimizer uses a sampled-frequency H-infinity-style objective for a fixed low-order controller family. It does not implement full-order `hinfsyn` synthesis or prove robust stability for all possible plant uncertainty. See the [model notes](docs/model.md), [review record](OPUS_REVIEW_REQUIRED.md) and [verification log](docs/verification.log).

## Simulation output

![Overview](output/design/overview.png)
