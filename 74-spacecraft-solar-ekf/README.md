# 74 — spacecraft solar-array Dual EKF

## In plain words

**How can a spacecraft tell panel aging from a temporary change in sunlight?**

1. The simulated panel receives different amounts of sunlight as its orientation and distance from the Sun change. A separate slow decline represents aging.
2. Once a day, the estimator briefly runs the panel at half voltage and compares the current with what the measured sunlight should produce. The difference updates its degradation estimate.
3. Compare that estimate with the simulated decline across the year. A brief fall in power need not mean the panel permanently lost capacity. The answer depends on an accurate light sensor: a 1% light error looks like 1% aging.

**[Open the interactive 3D view and traces ↗](https://shonzinger-spec.github.io/ee-portfolio/#74)** · [View the source data](output/mission_trace.csv)

Panel span represents the remaining fraction after true and estimated degradation.

[![Solar array state estimation · True degradation and Estimate · Time (days)](../docs/motion/74.gif)](https://shonzinger-spec.github.io/ee-portfolio/#74)

**Reading the results**

Follow the distance between the estimated and true degradation curves over the mission. Use the mission log to check the illumination conditions around a deviation before interpreting it as an abrupt change in panel health.

## Implementation

A deterministic one-year spacecraft solar-array simulation with inverse-square solar intensity, panel incidence/orientation, repeating 60-minute sunlight / 35-minute eclipse cycles, a simplified single-diode I–V curve, and two scalar Kalman filters: one for slow degradation, one for the peak-power voltage. The voltage estimate sets the operating point; plain perturb-and-observe is available as a baseline (`tracking="perturb"`).

## Simulation output

![Dual ekf](output/dual_ekf.svg)

## Results over the simulated year

| Case | Final aging error (percentage points) | Typical voltage error | Energy collected |
|---|---|---|---|
| Accurate sensors | 0.01 | 0.06 V | 99.6% |
| Temperature sensor 5 °C high | 0.01 | 0.06 V | 99.6% |
| Light sensor 1% high | 0.94 | 0.06 V | 99.6% |
| Plain perturb-and-observe | none measured | 1.6 V | 99.6% |

The true aging over the year is 1.83 points.

## Run

Requires Python 3.10+; standard library only.

```sh
python3 -m unittest discover -s tests -v
sh tests/negative_gate.sh
python3 -m solar --out output --duration-days 365 --dt 300 --seed 74026
```

The run writes a daily trace, summary, and SVG showing model truth versus estimates. The event rate and degradation curves are synthetic assumptions, not mission data.

## Limits

See the [model](docs/model.md), [review record](OPUS_REVIEW_REQUIRED.md) and [verification log](docs/verification.log). The implementation is an educational estimator harness. It is not an ephemeris, radiation transport, mission power budget, qualified solar-cell model, or flight software product. No mission-lifetime or spacecraft reliability claim follows from the simulation.
