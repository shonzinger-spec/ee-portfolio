# Islanded microgrid droop simulator

## In plain words

Two simulated generators share a load without a connection to a larger grid. When demand rises, their frequency response changes how much active power each contributes. The model also tracks the relationship between reactive power and voltage.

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
