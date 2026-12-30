# EV HVIL edge-capture monitor

## In plain words

**How can a controller tell a broken interlock wire from an electrical glitch?**

1. A healthy loop sends a repeating signal. The monitor timestamps each rising and falling edge and checks the interval since the previous one.
2. It rejects pulses that arrive too soon or out of sequence. Only three correct intervals in a row refresh the timer used to detect a missing signal.
3. Compare the brief glitch at 5.1 ms with the cut wire at 10 ms. The glitch only produces rejected edges. The cut causes a timeout, even though noise pulses keep arriving.

**[Explore the simulation in Signal Lab ↗](https://shonzinger-spec.github.io/ee-portfolio/#60)** · [View the source data](output/hvil_sim.csv)

[![High-voltage interlock timing · Accepted and Rejected · Time (µs)](../docs/motion/60.gif)](https://shonzinger-spec.github.io/ee-portfolio/#60)

**Reading the results**

The preview counts accepted and rejected edges in the reference capture. After the cut, some noise edges are still accepted because their width matches the real signal. They do not keep the loop healthy, because three correct intervals never occur in a row.

## Implementation

A host-testable embedded C monitor for a simulated 1 kHz high-voltage interlock loop. It checks alternating input-capture edges against a half-period window and reports `BROKEN` when no run of three correct intervals has been seen for 3 ms. The timer starts at initialization, so a loop that is already open at power-up is also reported. In the demo the wire is cut just after the edge at 10.0 ms and the state is `BROKEN` at the 13.1 ms poll, a 3.1 ms detection against a 10 ms requirement.

After a break, eight correct intervals in a row are needed before the state returns to healthy. In a test of 10,000 cut wires at each of five random noise rates from 200 to 5,000 edges per second, every one was reported at 10 ms.

This is educational firmware logic using a host compiler and synthetic timestamps. It is not safety-certified, tied to a specific MCU, or suitable for a real vehicle without platform integration and independent safety engineering.

## Simulation output

**Recreate the plot** · Install the project dependencies and Matplotlib, then run `PYTHONPATH=. python3 scripts/plot_results.py` from this folder.

![Hvil state trace](docs/img/hvil_state_trace.png)

## Build and run

```sh
make test
make sim
./tests/negative_gate.sh
```

`make sim` writes the state trace to `output/hvil_sim.csv`. See [design notes](docs/model.md), [verification log](docs/verification.log), and the [review record](OPUS_REVIEW_REQUIRED.md).
