# Islanded microgrid droop simulator

## In plain words

**How do two generators share a sudden increase in demand without a central dispatcher?**

1. Each simulated generator monitors frequency and voltage. A small frequency drop prompts additional real power, while voltage changes affect reactive power.
2. The chosen response slopes determine how much each generator contributes. Their outputs in turn change the shared electrical conditions.
3. Compare the final power split with the frequency dip during the transition. Reaching the desired split and recovering smoothly are separate objectives.

**[Explore the simulation in Signal Lab ↗](https://shonzinger-spec.github.io/ee-portfolio/#124)** · [View the source data](output/timeseries.csv)

[![Islanded microgrid droop · Frequency · Time (s)](../docs/motion/124.gif)](https://shonzinger-spec.github.io/ee-portfolio/#124)

**Reading the results**

Locate the frequency minimum after the load change and follow the recovery. The individual generator columns in the time series show how the extra demand is divided. Similar final frequencies can accompany different contributions from the two sources.

## Implementation

A reduced-order Python time-domain simulator for parallel virtual synchronous generators. It models P-f active-power droop, Q-V reactive-power droop, generator power-response lags, aggregate frequency inertia/damping, common-bus voltage response, and piecewise load steps.

Run the module with: MPLCONFIGDIR=/tmp/droop-mpl PYTHONPATH=. python -m droop --input examples/islanded.json --output output
Run tests with: MPLCONFIGDIR=/tmp/droop-mpl PYTHONPATH=. pytest -q
Run the negative gate with: bash tests/negative_gate.sh

The sample has two synthetic generators and multi-megawatt/Mvar steps. It writes timeseries CSV, summary JSON, and separate frequency, voltage, active-power, and reactive-power traces. This is not electromagnetic-transient simulation or a validated microgrid design. Opus review is required before considering it verified.

## Simulation output

![Droop response](output/droop_response.png)
