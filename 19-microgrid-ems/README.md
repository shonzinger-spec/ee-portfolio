# Microgrid energy-management MILP (simulated, open source)

## In plain words

A microgrid must meet demand even when solar output drops. This scheduler plans a day of grid purchases, diesel generation and battery use together. A decision to discharge now changes how much energy is available for the evening.

**[Explore the simulation in Signal Lab ↗](https://shonzinger-spec.github.io/ee-portfolio/#19)** · [View the source data](docs/dispatch.csv)

[![Microgrid energy dispatch · Load and Solar used · Time (h)](../docs/motion/19.gif)](https://shonzinger-spec.github.io/ee-portfolio/#19)

**Reading the results**

Compare the load and solar curves hour by hour. The gap is the demand that the remaining sources must cover before accounting for battery charging. The dispatch table separates those contributions and shows when the battery changes roles.

## Implementation

A SciPy/HiGHS mixed-integer optimizer schedules solar, a grid import connection, a 500 kW diesel generator, and a battery for one hourly-dispatch day. It includes a time-of-use tariff, diesel fuel/fixed/startup costs, battery throughput degradation cost, charge/discharge exclusivity, efficiency-adjusted state-of-charge dynamics, and an explicit high-cost unserved-load variable. Initial and final battery energy are equal so the daily objective cannot benefit from emptying the battery at the horizon.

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

This is a single-node hourly dispatch model. It omits network power flow, voltage/frequency dynamics, generator ramping/minimum up/down times, fuel inventory, demand charges, export revenue, and detailed battery aging. It has no control-system or grid-code certification. Check the assumptions and independent review request in [OPUS_REVIEW_REQUIRED.md](OPUS_REVIEW_REQUIRED.md) before interpreting results.
