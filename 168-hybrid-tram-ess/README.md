# Hybrid tram energy storage model (Prompt 168)

## In plain words

A tram draws short bursts of power when it accelerates and returns power when it brakes. The controller assigns the slower changes to the battery and asks an ultracapacitor to handle the faster part of the demand.

**[Open the interactive 3D view and traces ↗](https://shonzinger-spec.github.io/ee-portfolio/#168)** · [View the plotting code](scripts/plot_results.py)

The two stationary tram symbols compare traction demand and battery power. Teal shows negative power.

[![Tram energy storage · Demand and Battery · Time (s)](../docs/motion/168.gif)](https://shonzinger-spec.github.io/ee-portfolio/#168)

**Reading the results**

Compare the sharp demand changes with the smoother battery request. The remaining power has to come from another source or be absorbed elsewhere when the capacitor reaches a limit. The battery-only case provides a reference for the comparison.

## Implementation

This simulation splits signed tram traction and regenerative-braking demand between a lithium-titanate battery proxy and an ultracapacitor proxy. A low-pass battery request sends fast residual pulses to the capacitor. Both stores obey SOC, power and conversion-efficiency limits. A battery-only case provides a comparison baseline.

## Simulation output

**Recreate the plot** · Install the project dependencies and Matplotlib, then run `PYTHONPATH=. python3 scripts/plot_results.py` from this folder.

![Hybrid split](docs/img/hybrid_split.png)

## Run

```sh
python3 -m pip install -r requirements.txt
python3 -m pytest -q
python3 -m traction --config examples/demo.json --out output/demo
tests/negative_gate.sh
```

## Limits

The duty cycle and storage parameters are synthetic. The equivalent-full-cycle and cycle-throughput reduction values are comparative throughput proxies; they do not predict chemistry-specific aging, warranty life, vehicle range, safety, or an actual tram's energy balance. See [`docs/model.md`](docs/model.md).
