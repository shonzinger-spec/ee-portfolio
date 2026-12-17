# Hybrid tram energy storage model (Prompt 168)

**[Explore the simulation in Signal Lab ↗](https://shonzinger-spec.github.io/ee-portfolio/#168)**

[![Tram energy storage · Demand and Battery · Time (s)](../docs/motion/168.gif)](https://shonzinger-spec.github.io/ee-portfolio/#168)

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
