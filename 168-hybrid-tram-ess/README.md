# Hybrid tram energy storage model

## In plain words

**Can a capacitor absorb the sharp power bursts that would otherwise reach a tram battery?**

1. The simulation reads signed power demand, including braking intervals when energy flows back into storage.
2. A filter sends slower changes to the battery and the remaining fast pulses to the ultracapacitor. Between pulses the battery brings the capacitor back to half charge.
3. Compare battery peaks with the battery-only case. If the capacitor fills or empties, its ability to absorb the next burst changes.

**[Open the interactive 3D view and traces ↗](https://shonzinger-spec.github.io/ee-portfolio/#168)** · [View the plotting code](scripts/plot_results.py)

The two stationary tram symbols compare traction demand and battery power. Teal shows negative power.

[![Tram energy storage · Demand and Battery · Time (s)](../docs/motion/168.gif)](https://shonzinger-spec.github.io/ee-portfolio/#168)

**Reading the results**

| | Battery alone | With capacitor |
|---|---|---|
| Battery peak | 250 kW (its limit) | 180 kW |
| Driving demand not served | 0.93 kWh of 4.04 | none |
| Braking energy lost | 2.32 kWh of 3.08 | none |
| Energy through the battery | 3.88 kWh | 4.05 kWh |
| The same, per kWh of driving | 1.25 | 1.00 |

The capacitor takes the sharp pulses, so the battery works more calmly and the tram gets all the power it asks for. The energy passing through the battery is not lower.

Size matters. With 1.5 kWh or less the capacitor runs empty and the battery peak stays at 250 kW. More than 2 kWh brings nothing further on this trip.

## Implementation

This simulation splits signed tram traction and regenerative-braking demand between a lithium-titanate battery proxy and an ultracapacitor proxy. Both stores have limits for charge, power and efficiency. What the capacitor cannot do goes back to the battery. The same trip is also run with the battery alone, and with capacitors of seven sizes.

## Simulation output

**Recreate the plot** · Install the project dependencies and Matplotlib, then run `python3 scripts/plot_results.py` from this folder.

![Hybrid split](docs/img/hybrid_split.png)

## Run

```sh
python3 -m pip install -r requirements.txt
python3 -m pytest -q
python3 -m traction --config examples/demo.json --out output/demo
tests/negative_gate.sh   # breaks 21 rules one at a time
```

## Limits

The duty cycle and storage parameters are synthetic. The cycle and throughput figures do not predict chemistry-specific aging, warranty life, vehicle range, safety, or an actual tram's energy balance. See the [model notes](docs/model.md), [review record](OPUS_REVIEW_REQUIRED.md) and [verification log](docs/verification.log).
