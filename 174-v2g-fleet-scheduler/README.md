# EV fleet V2G day-ahead scheduler

## In plain words

**Can a fleet shift charging to cheaper hours and still have every car ready on time?**

1. Each simulated vehicle has a connection window, starting charge, departure target and limits on energy transfer.
2. The optimizer chooses hourly charging and discharge amounts for 1,000 vehicles while respecting the shared grid connection and individual battery limits.
3. Compare the schedule with charging as early as possible. Check departure charge and fleet peaks alongside the cost to see what the schedule achieves.

**[Explore the simulation in Signal Lab ↗](https://shonzinger-spec.github.io/ee-portfolio/#174)** · [View the plotting code](scripts/plot_results.py)

[![Vehicle-to-grid scheduling · Baseline import · Time (h)](../docs/motion/174.gif)](https://shonzinger-spec.github.io/ee-portfolio/#174)

**Reading the results**

The preview shows the earliest-charge baseline. Compare it with the optimized bars below to see which hours move and when vehicles return energy to the grid. The comparison uses the same fleet availability and departure requirements.

## Implementation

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
