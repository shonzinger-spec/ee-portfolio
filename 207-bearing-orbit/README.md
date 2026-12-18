# Active bearing rotor orbit

## In plain words

**How does feedback damping change rotor whirl?**

1. Offset a virtual rotor and apply a rotating imbalance force.
2. Compile a C controller and update its two independent PID loops at each integration step.
3. Compare radial excursion with the controller effort limited on each axis. The stronger damping reduced the late orbit radius from about 3.0 to 1.9 µm.

**[Explore the 3D model ↗](https://shonzinger.com/lab/#207)** · [Run data](../docs/data/207.json)

[![Active bearing rotor orbit](../docs/motion/207.gif)](https://shonzinger.com/lab/#207)

The shaft center traces a magnified orbit inside the bearing. The line shows the full run.

## Reading the experiment

The horizontal axis is time (ms). The plotted series are Horizontal, Vertical (µm). Change the scenario to compare runs at the same position. The table uses the full calculation before display sampling.

| Scenario | tail radius um |
| --- | ---: |
| Damping 90 | 2.9535 |
| Damping 290 | 1.87778 |

## Reproduce and check

Run these commands from this directory in a Python 3.13 virtual environment. A C compiler named cc builds the per-axis controller.

```sh
python3 -m pip install -r requirements.txt
python3 study.py > run.json
```

[The calculation](study.py) uses a fixed seed where randomness is involved. The script checks the numerical conditions below before exporting the curves. A failed assertion stops the run.

- `max(radius[-500:])<10`

## Scope

Normalized rigid rotor, ideal sensors and independent axes exclude flexible modes and drive delays. This is an educational model for study 207.
