# Backup transfer event timeline

## In plain words

**How long can a facility ride through a delayed transfer?**

1. Schedule a utility loss, limited battery hold-up, generator pickup and eventual utility return.
2. Use a discrete-event clock to switch sources and sample delivered power every quarter second.
3. Integrate the deficit to distinguish a late pickup from an uninterrupted transfer. A 14-second pickup left a four-second gap after the battery expired.

**[Explore the interactive trace ↗](https://shonzinger.com/lab/#181)** · [Run data](../docs/data/181.json)

[![Backup transfer event timeline](../docs/motion/181.gif)](https://shonzinger.com/lab/#181)

## Reading the experiment

The horizontal axis is time (s). The plotted series are Served, Requested (kW). Change the scenario to compare runs at the same position. The table uses the full calculation before display sampling.

| Scenario | outage s | unserved kWh |
| --- | ---: | ---: |
| 14 s pickup | 4 | 0.555556 |
| 6 s pickup | 0 | 0 |
| 25 s pickup | 15 | 2.08333 |

## Reproduce and check

Run these commands from this directory in a Python 3.13 virtual environment.

```sh
python3 -m pip install -r requirements.txt
python3 study.py > run.json
```

[The calculation](study.py) uses a fixed seed where randomness is involved. The script checks the numerical conditions below before exporting the curves. A failed assertion stops the run.

- `lost==max(0,delay-10)`

## Scope

Fixed event times exclude voltage transients and equipment reliability predictions. This is an educational model for study 181.
