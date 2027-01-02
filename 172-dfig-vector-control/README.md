# DFIG stator-flux vector control

## In plain words

**How does a wind generator follow changing wind while controlling power sent to the grid?**

1. The rotor speed sets how much power is requested. This lets the turbine settle at the speed where it catches the most wind.
2. The controller expresses measured electrical quantities in a rotating reference frame. It adjusts rotor currents to influence useful power and reactive power separately.
3. Compare requested and exported power after a wind change and after an order to reduce power. The gap shows how quickly the electrical control follows.

**[Open the interactive 3D view and traces ↗](https://shonzinger-spec.github.io/ee-portfolio/#172)** · [View the plotting code](scripts/plot_results.py)

Alternating generator sectors track reference and exported power on separate normalized scales.

[![Wind generator vector control · Reference and Export · Time (s)](../docs/motion/172.gif)](https://shonzinger-spec.github.io/ee-portfolio/#172)

**Reading the results**

| Event | What happens |
|---|---|
| 1 s: wind rises from 9 to 10.5 m/s | The turbine gains 500 kW at once. The export follows over several seconds, because the heavy rotor has to speed up first. |
| 7 s: 400 kvar of reactive power requested | Delivered after 5 ms. Active power hardly moves. |
| 8 s: power capped at 800 kW | Reached within 2 % after 19 ms. The surplus speeds up the rotor. |

The electrical control is a hundred times faster than the turbine. What limits the response to wind is the mass of the rotor.

When the cap arrives, the export jumps up for a moment before it falls. The converter has to reverse its voltage quickly to bring the current down.

## Implementation

This Python simulation solves the stator and rotor flux equations together with the shaft speed, with a fourth-order method. The controller runs in a frame aligned with the stator flux. Two slow loops correct active and reactive power; a fast loop controls the rotor current within a voltage and a current limit.

## Simulation output

**Recreate the plot** · Install the project dependencies and Matplotlib, then run `python3 scripts/plot_results.py` from this folder.

![Wind steps, power tracking, rotor current and speed](docs/img/dfig_response.png)

## Run

```sh
python3 -m pip install -r requirements.txt
python3 -m pytest -q
python3 -m dfig --config examples/demo.json --out output/demo
tests/negative_gate.sh   # breaks 21 rules one at a time
```

## Limits

The model is averaged and synthetic. It omits switching converters, DC-link dynamics, blade angle control, twisting of the shaft, grid faults, grid-code functions and measured machine parameters. The demonstration is not a validated wind turbine design or grid-connection assessment.

See the [model notes](docs/model.md), [review record](OPUS_REVIEW_REQUIRED.md) and [verification log](docs/verification.log).
