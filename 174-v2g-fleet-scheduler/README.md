# EV fleet V2G day-ahead scheduler (Prompt 174)

**[Explore the simulation in Signal Lab ↗](https://shonzinger-spec.github.io/ee-portfolio/#174)**

[![Vehicle-to-grid scheduling · Baseline import · Time (h)](../docs/motion/174.gif)](https://shonzinger-spec.github.io/ee-portfolio/#174)

This Python tool uses `scipy.optimize.linprog` and sparse constraints to schedule 1000 EVs over 24 hourly periods. It optimizes synthetic positive day-ahead prices subject to individual plug-in windows, SOC targets, charge/discharge limits, fleet import/export caps and per-vehicle throughput budgets. A deterministic earliest-charge baseline is included.

## Simulation output

**Recreate the plot** · Install the project dependencies and Matplotlib, then run `PYTHONPATH=. python3 scripts/plot_results.py` from this folder.

![Fleet dispatch](docs/img/fleet_dispatch.png)

## Run

```sh
python3 -m pip install -r requirements.txt
python3 -m pytest -q
python3 -m v2g --config examples/demo.json --out output/demo
```

## Limits

The example uses synthetic fleet, price, charger and health-budget data. Health cost and throughput are simplified degradation proxies, not cell-aging estimates. The LP expects non-negative prices and does not model discrete charger modes, stochastic departures, network constraints, taxes, tariff rules or financial risk. It is not an operating recommendation.
