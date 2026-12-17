# Islanded microgrid droop simulator

**[Explore the simulation in Signal Lab ↗](https://shonzinger-spec.github.io/ee-portfolio/#124)**

[![Islanded microgrid droop · Frequency · Time (s)](../docs/motion/124.gif)](https://shonzinger-spec.github.io/ee-portfolio/#124)

A reduced-order Python time-domain simulator for parallel virtual synchronous generators. It models P-f active-power droop, Q-V reactive-power droop, generator power-response lags, aggregate frequency inertia/damping, common-bus voltage response, and piecewise load steps.

Run the module with: MPLCONFIGDIR=/tmp/droop-mpl PYTHONPATH=. python -m droop --input examples/islanded.json --output output
Run tests with: MPLCONFIGDIR=/tmp/droop-mpl PYTHONPATH=. pytest -q
Run the negative gate with: bash tests/negative_gate.sh

The sample has two synthetic generators and multi-megawatt/Mvar steps. It writes timeseries CSV, summary JSON, and separate frequency, voltage, active-power, and reactive-power traces. This is not electromagnetic-transient simulation or a validated microgrid design. Opus review is required before considering it verified.

## Simulation output

![Droop response](output/droop_response.png)
