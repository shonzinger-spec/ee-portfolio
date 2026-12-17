# Cortex-M NVIC event simulator

## In plain words

**How long must an interrupt wait when another handler is already running?**

1. The simulator places interrupt requests on a cycle-by-cycle timeline with configured priorities.
2. A higher preemption priority can interrupt an active handler. Other pending requests wait, and subpriority helps decide which eligible request runs next.
3. Measure the gap from request to handler entry. It includes the work already in progress and the processor’s entry and return overhead.

**[Explore the simulation in Signal Lab ↗](https://shonzinger-spec.github.io/ee-portfolio/#116)** · [View the source data](output/trace.json)

[![Interrupt latency · Arrivals and Handler starts · Cycle](../docs/motion/116.gif)](https://shonzinger-spec.github.io/ee-portfolio/#116)

**Reading the results**

The gap between cumulative arrivals and handler starts shows requests awaiting service. Open the event log to see which interrupt was delayed and whether a higher-priority arrival changed the order. The cycle counts depend on the configured timing model.

## Implementation

A Python cycle-level model of nested interrupt arbitration. It applies configurable preemption priority and subpriority, exception entry/return costs, handler execution cycles, preemption, tail-chaining, and late-arrival vector replacement. It reports first-service latency and creates a JSON trace and timeline plot.

```bash
python -m pip install -r requirements.txt
MPLCONFIGDIR=/tmp/nvic-mpl PYTHONPATH=. python -m nvic_sim --input examples/scenario.json --output output
MPLCONFIGDIR=/tmp/nvic-mpl PYTHONPATH=. pytest -q
bash tests/negative_gate.sh
```

Lower numeric priorities are treated as higher urgency. Subpriority orders pending peers but cannot preempt an active interrupt with the same preemption group. This is a configurable event simulator, not a cycle-accurate ARM implementation. See [model limitations](docs/model.md). **Opus review is required before this is considered verified.**

## Simulation output

![Latency timeline](output/latency_timeline.png)
