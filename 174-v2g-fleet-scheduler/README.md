# EV fleet V2G day-ahead scheduler

## In plain words

**Can a fleet shift charging to cheaper hours and still have every car ready on time?**

1. Each simulated vehicle has a connection window, starting charge, departure target and limits on energy transfer.
2. The optimizer chooses hourly charging and discharge amounts for 1,000 vehicles while respecting the shared grid connection and individual battery limits.
3. Compare the schedule with charging as early as possible. Check departure charge and fleet peaks alongside the cost to see what the schedule achieves.

**[Explore the simulation in Signal Lab ↗](https://shonzinger-spec.github.io/ee-portfolio/#174)** · [View the plotting code](scripts/plot_results.py)

[![Vehicle-to-grid scheduling · Charge at once and Scheduled · Time (h)](../docs/motion/174.gif)](https://shonzinger-spec.github.io/ee-portfolio/#174)

**Reading the results**

The preview compares charging at once with the cheapest schedule. Below zero, the cars feed the grid.

| Case | Cost for the day | Highest grid power |
|---|---|---|
| Charge at once | $1,858 | 1,676 kW |
| Charge at the best hours | $1,704 | 2,500 kW (limit) |
| Also feed the grid | $1,646 | 2,500 kW (limit) |
| Also feed the grid, peak no higher than at first | $1,750 | 1,676 kW |

All 1,000 cars are ready in time in every case. Most of the saving comes from charging at better hours. Feeding the grid adds a little, if battery wear costs no more than one cent per kWh.

All cars choose the same cheap hours, so the peak rises by half. A grid operator may charge for that, which is not included.

## Implementation

This Python tool uses `scipy.optimize.linprog` and sparse constraints to schedule 1000 EVs over 24 hourly periods. It finds the lowest cost within each car's parking time, charge target and power limits, a limit on energy through each battery, and the limits of the shared grid connection. Three other ways to charge are calculated for comparison.

## Simulation output

**Recreate the plot** · Install the project dependencies and Matplotlib, then run `python3 scripts/plot_results.py` from this folder.

![Fleet dispatch](docs/img/fleet_dispatch.png)

## Run

```sh
python3 -m pip install -r requirements.txt
python3 -m pytest -q
python3 -m v2g --config examples/demo.json --out output/demo
tests/negative_gate.sh   # breaks 21 rules one at a time
```

## Limits

The example uses synthetic fleet, price and charger data. Wear is a fixed cost per kWh, not an estimate of battery aging. Prices must not be negative. The program does not model discrete charger modes, stochastic departures, network constraints, taxes, tariff rules or financial risk. It is not an operating recommendation.

See the [model notes](docs/model.md), [review record](OPUS_REVIEW_REQUIRED.md) and [verification log](docs/verification.log).
