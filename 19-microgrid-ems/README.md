# Microgrid energy-management MILP (simulated, open source)

## In plain words

**When should a microgrid use stored energy instead of buying electricity?**

1. The optimizer receives hourly demand, solar production, grid prices and limits on the generator and battery.
2. It balances supply against demand for each hour while carrying battery charge into the next hour. Starting the generator and saving energy for later both affect the schedule.
3. Read the dispatch beside the charge history. Cheap electricity now may be worth storing if it displaces a more expensive purchase later.

**[Explore the simulation in Signal Lab ↗](https://shonzinger-spec.github.io/ee-portfolio/#19)** · [View the source data](docs/dispatch.csv)

[![Microgrid energy dispatch · Load and Solar used · Time (h)](../docs/motion/19.gif)](https://shonzinger-spec.github.io/ee-portfolio/#19)

**Reading the results**

Compare the load and solar curves hour by hour. The gap is the demand that the remaining sources must cover before accounting for battery charging. The dispatch table separates those contributions and shows when the battery changes roles.

## Implementation

A SciPy/HiGHS mixed-integer optimizer schedules solar, a grid import connection, a 500 kW diesel generator, and a battery for one hourly-dispatch day. It includes a time-of-use tariff, diesel fuel/fixed/startup costs, battery throughput degradation cost, charge/discharge exclusivity, efficiency-adjusted state-of-charge dynamics, and an explicit high-cost unserved-load variable. Initial and final battery energy are equal so the daily objective cannot benefit from emptying the battery at the horizon.

The solver runs to zero optimality gap. For the example day the cost is $1,116.59, and an independent dynamic program in the tests gives the same answer. Without the battery the cost is $1,140.20, so the battery saves $23.61 under these assumptions. The generator is assumed to be off before the first hour.

## Simulation output

![Dispatch plot](docs/dispatch_plot.png)

## Run

```sh
python3 -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
make test
make negative
make run
```

`make run` creates `docs/dispatch.csv` and `docs/dispatch_plot.png`. The captured run and negative-gate outputs are in `docs/run.log` and `docs/negative_gate.log`. All input profiles and cost coefficients are illustrative; the objective is an optimized result for those assumptions, not a tariff quote or an operating recommendation.

This is a single-node hourly dispatch model. It omits network power flow, voltage/frequency dynamics, generator ramping/minimum up/down times, fuel inventory, demand charges, export revenue, and detailed battery aging. It has no control-system or grid-code certification. Check the assumptions before interpreting results. See [the review record](OPUS_REVIEW_REQUIRED.md) for what was checked.
