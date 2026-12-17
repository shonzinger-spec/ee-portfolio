# Microgrid islanding relay simulation (Prompt 176)

**[Explore the simulation in Signal Lab ↗](https://shonzinger-spec.github.io/ee-portfolio/#176)**

[![Islanding detection · Island (matched load) and Grid connected · Time (s)](../docs/motion/176.gif)](https://shonzinger-spec.github.io/ee-portfolio/#176)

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
