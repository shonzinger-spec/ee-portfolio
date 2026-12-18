# Audio-frequency rail shunting

## In plain words

**How does an axle change the signal reaching the end of a rail section?**

1. Divide unequal rails and ballast leakage into short differential sections.
2. Solve complex node voltages with and without a low-resistance shunt midway down the line.
3. Read the reduction at the receiver as the carrier frequency changes. The modeled axle cut receiver voltage by more than 35 dB at both frequencies.

**[Explore the 3D model ↗](https://shonzinger.com/lab/#163)** · [Run data](../docs/data/163.json)

[![Audio-frequency rail shunting](../docs/motion/163.gif)](https://shonzinger.com/lab/#163)

Rail colors show voltages with and without a shunt on two illustrative parallel tracks.

## Reading the experiment

The horizontal axis is distance (km). The plotted series are Clear, Shunted (V). Change the scenario to compare runs at the same position. The table uses the full calculation before display sampling.

| Scenario | attenuation dB |
| --- | ---: |
| 1000 Hz | 35.4636 |
| 2400 Hz | 40.8974 |

## Reproduce and check

Run these commands from this directory in a Python 3.13 virtual environment.

```sh
python3 -m pip install -r requirements.txt
python3 study.py > run.json
```

[The calculation](study.py) uses a fixed seed where randomness is involved. The script checks the numerical conditions below before exporting the curves. A failed assertion stops the run.

- `loaded[-1]<clear[-1]`

## Scope

Lumped differential ladder excludes common-mode coupling and real detection thresholds. This is an educational model for study 163.
