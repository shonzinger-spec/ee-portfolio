# Robust loop-shaping controller design

## In plain words

A controller tuned for one actuator can behave differently when a flexible mode shifts. This search evaluates each candidate across several simulated plants and gives particular weight to the case where the controller performs worst.

**[Explore the simulation in Signal Lab ↗](https://shonzinger-spec.github.io/ee-portfolio/#144)** · [View the source data](output/design/nominal_step.csv)

[![Robust loop shaping · Nominal response · Time (s)](../docs/motion/144.gif)](https://shonzinger-spec.github.io/ee-portfolio/#144)

**Reading the results**

The step response shows the nominal behavior. Check the sensitivity curves and stability margins for the other plants before judging the design. The search covers the modeled variations and sampled frequencies only.

## Implementation

This simulated, open-source project tunes a compact PI-plus-rolloff controller for a synthetic flexible-mode actuator. It searches a parameterized controller family against a sampled-frequency minimax weighted sensitivity objective over a finite set of plant variations, then reports closed-loop poles, crossover, phase/gain margins, peak sensitivity, weighted norm proxy, and step response.

```bash
python -m pip install -r requirements.txt
python -m loopshape --scenario examples/flexible_actuator.json --output output/design
python -m unittest discover -s tests -v
bash tests/negative_gate.sh
```

The result is an educational robust loop-shaping demonstration. The optimizer uses a sampled-frequency H-infinity-style objective for a fixed low-order controller family. It does not implement full-order `hinfsyn` synthesis or prove robust stability for all possible plant uncertainty. See [model notes](docs/model.md), [verification log](docs/verification.log), and the [Opus review checklist](OPUS_REVIEW_REQUIRED.md).

## Simulation output

![Overview](output/design/overview.svg)
