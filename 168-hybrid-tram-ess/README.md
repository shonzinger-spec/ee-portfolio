# Hybrid tram energy storage model

## In plain words

**Can a capacitor absorb the sharp power bursts that would otherwise reach a tram battery?**

1. The simulation reads signed power demand, including braking intervals when energy flows back into storage.
2. A filter sends slower changes to the battery and the remaining fast pulses to the ultracapacitor. Both have power and stored-energy limits.
3. Compare battery peaks with the battery-only case. If the capacitor fills or empties, its ability to absorb the next burst changes.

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
