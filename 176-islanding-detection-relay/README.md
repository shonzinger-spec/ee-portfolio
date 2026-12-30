# Microgrid islanding relay simulation

## In plain words

**How can a relay recognize a disconnected grid when local supply and demand happen to match?**

1. The inverter model adds a small known variation to its commands. A connected grid and an isolated local network respond differently to that variation.
2. The relay checks whether the measured frequency follows the injected pattern, after removing steady offset and drift.
3. In the red trace the grid separates at 1.5 seconds. Compare the response before and after. Ordinary voltage and frequency readings can remain close to normal even when the correlation changes.

**[Explore the simulation in Signal Lab ↗](https://shonzinger-spec.github.io/ee-portfolio/#176)** · [View the plotting code](scripts/plot_results.py)

[![Islanding detection · Island (matched load) and Grid connected · Time (s)](../docs/motion/176.gif)](https://shonzinger-spec.github.io/ee-portfolio/#176)

**Reading the results**

Compare the islanded and connected frequency traces. The relay looks for a response that follows the injected pattern over time. The other panels show how that evidence accumulates before the simulated trip latches, 0.82 seconds after separation in this run.

## Implementation

This Python project simulates an inverter injecting a bounded active-frequency dither and reactive-power dither. A reduced-order grid/island response model feeds a relay that estimates the dither-shaped frequency response over one second, applies persistence, and latches a trip. A trip needs a response of at least half the injected frequency variation that also explains at least 60% of the measured variation. Frequency and voltage limits, and readings missing for 0.1 s, also cause a trip, and the cause is reported. The matched-load island case keeps passive frequency and voltage inside their bands so the active response path is exercised.

## Simulation output

**Recreate the plot** · Install the project dependencies and Matplotlib, then run `PYTHONPATH=. python3 scripts/plot_results.py` from this folder.

![Relay response](docs/img/relay_response.png)

## Run

```sh
python3 -m pip install -r requirements.txt
python3 -m pytest -q
./tests/negative_gate.sh
python3 -m relay --config examples/demo.json --out output/demo
```

## What the tests cover

- Separation at ten points in the dither cycle, with 5 and 20 mHz of measurement noise: detected within 1.5 s each time.
- A connected grid with frequency ramps of 0.05 to 1 Hz/s, steps of 0.1 and 0.3 Hz, a steady 0.3 Hz offset, and swings from 0.3 to 1.5 Hz and from 2.5 to 3 Hz: no trip.

## Limits

- A grid swing close to the 2 Hz dither frequency (about 1.6 to 2.3 Hz) looks like an island and can cause a false trip.
- An island that responds less than about 45% as strongly as modeled is not detected by the active method.
- Several inverters with different dither can cancel each other. That is not modeled.

Grid stiffness and island response are synthetic gains, not an RLC electromagnetic transient model. This software is not a certified ANSI 78/81R relay, protection coordination study, IEEE 1547.1 test, or trip-setting recommendation. Hardware-in-the-loop and utility acceptance testing would be required for real protection use.
