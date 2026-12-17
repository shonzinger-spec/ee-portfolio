# Prompt 74 — spacecraft solar-array Dual EKF

**[Explore the simulation in Signal Lab ↗](https://shonzinger-spec.github.io/ee-portfolio/#74)**

[![Solar array state estimation · True degradation and Estimate · Time (days)](../docs/motion/74.gif)](https://shonzinger-spec.github.io/ee-portfolio/#74)

A deterministic one-year spacecraft solar-array simulation with inverse-square solar intensity, panel incidence/orientation, repeating 60-minute sunlight / 35-minute eclipse cycles, a simplified single-diode I–V curve, perturb-and-observe MPPT, and separate scalar EKFs for peak-power voltage and slow array degradation.

## Simulation output

![Dual ekf](output/dual_ekf.svg)

## Run

Requires Python 3.10+; standard library only.

```sh
python3 -m unittest discover -s tests -v
sh tests/negative_gate.sh
python3 -m solar --out output --duration-days 365 --dt 300 --seed 74026
```

The run writes a daily trace, summary, and SVG showing model truth versus estimates. The event rate and degradation curves are synthetic assumptions, not mission data.

## Limits

The implementation is an educational estimator harness. It is not an ephemeris, radiation transport, mission power budget, qualified solar-cell model, or flight software product. No mission-lifetime or spacecraft reliability claim follows from the simulation.
