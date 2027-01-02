# Cortex-M NVIC event simulator

## In plain words

**How long must an interrupt wait when another handler is already running?**

1. The simulator places interrupt requests on a cycle-by-cycle timeline with configured priorities.
2. A higher preemption priority can interrupt an active handler. Other pending requests wait, and subpriority helps decide which eligible request runs next.
3. Measure the gap from request to handler entry. It includes the work already in progress and the processor’s entry and return overhead. Every request is measured, not only the first.

**[Explore the simulation in Signal Lab ↗](https://shonzinger-spec.github.io/ee-portfolio/#116)** · [View the source data](output/trace.json)

[![Interrupt latency · Arrivals and Handler starts · Cycle](../docs/motion/116.gif)](https://shonzinger-spec.github.io/ee-portfolio/#116)

**Reading the results**

The gap between cumulative arrivals and handler starts shows requests awaiting service. Open the event log to see which interrupt was delayed and whether a higher-priority arrival changed the order. The cycle counts depend on the configured timing model.

In the example, the UART shows why a single measurement is not enough:

| Interrupt | Priority | Times served | Shortest wait | Longest wait |
|---|---|---|---|---|
| ADC | 0 (most urgent) | 1 | 9 cycles | 9 cycles |
| TIMER | 1 | 1 | 38 cycles | 38 cycles |
| UART | 2 | 2 | 12 cycles | 91 cycles |
| DMA | 3 | 1 | 12 cycles | 12 cycles |

The second UART request arrives while the first is still being handled, and must wait for it. The ADC waits less than a full entry of 12 cycles, because it takes over an entry already under way.

## Implementation

A Python event-driven model of nested interrupt arbitration, exact to the cycle for its rules. It applies configurable preemption priority and subpriority, exception entry/return costs, handler execution cycles, preemption, tail-chaining, abandoned returns, late arrivals, and one pending bit per interrupt. It reports the waiting time of every request and creates a JSON trace and timeline plot.

```bash
python -m pip install -r requirements.txt
MPLCONFIGDIR=/tmp/nvic-mpl PYTHONPATH=. python -m nvic_sim --input examples/scenario.json --output output
MPLCONFIGDIR=/tmp/nvic-mpl PYTHONPATH=. pytest -q
bash tests/negative_gate.sh   # breaks 20 rules one at a time
```

Lower numeric priorities are treated as higher urgency. Subpriority orders pending peers but cannot preempt an active interrupt with the same preemption group. This is a configurable event simulator, not a cycle-accurate ARM implementation. See the [model notes](docs/model.md), [review record](OPUS_REVIEW_REQUIRED.md) and [verification log](docs/verification.log).

## Simulation output

![Latency timeline](output/latency_timeline.png)
