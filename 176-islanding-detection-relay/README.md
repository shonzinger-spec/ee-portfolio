# Microgrid islanding relay simulation

## In plain words

**How can a relay recognize a disconnected grid when local supply and demand happen to match?**

1. The inverter model adds a small known variation to its commands. A connected grid and an isolated local network respond differently to that variation.
2. The relay checks whether the measured frequency repeatedly follows the injected pattern.
3. Compare the response before and after separation. Ordinary voltage and frequency readings can remain close to normal even when the correlation changes.

**[Explore the simulation in Signal Lab ↗](https://shonzinger-spec.github.io/ee-portfolio/#176)** · [View the plotting code](scripts/plot_results.py)

[![Islanding detection · Island (matched load) and Grid connected · Time (s)](../docs/motion/176.gif)](https://shonzinger-spec.github.io/ee-portfolio/#176)

**Reading the results**

Compare the islanded and connected frequency traces. The relay looks for a response that follows the injected pattern over time. The other panels show how that evidence accumulates before the simulated trip latches.

## Implementation

This Python project simulates an inverter injecting a bounded active-frequency dither and reactive-power dither. A reduced-order grid/island response model feeds a relay that estimates dither-correlated frequency response, applies persistence, and latches a trip. The matched-load island case keeps passive frequency and voltage inside their bands so the active response path is exercised.

## Simulation output

**Recreate the plot** · Install the project dependencies and Matplotlib, then run `PYTHONPATH=. python3 scripts/plot_results.py` from this folder.

![Relay response](docs/img/relay_response.png)

## Run

```sh
python3 -m pip install -r requirements.txt
python3 -m pytest -q
python3 -m relay --config examples/demo.json --out output/demo
```

## Limits

Grid stiffness and island response are synthetic gains, not an RLC electromagnetic transient model. This software is not a certified ANSI 78/81R relay, protection coordination study, IEEE 1547.1 test, or trip-setting recommendation. Hardware-in-the-loop and utility acceptance testing would be required for real protection use.
