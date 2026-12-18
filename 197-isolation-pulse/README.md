# Transient coupling across an isolation barrier

## In plain words

**How much of a fast edge crosses a nominally isolated interface?**

1. Excite two capacitive coupling stages with a smooth pulse.
2. Integrate the capacitance matrix with a resistive return on each node and vary the intermediate shunt.
3. Compare peak pickup and residual voltage after the pulse. Raising the shunt term reduced peak pickup from 2.16% to 0.36% of the input peak.

**[Explore the interactive trace ↗](https://shonzinger.com/lab/#197)** · [Run data](../docs/data/197.json)

[![Transient coupling across an isolation barrier](../docs/motion/197.gif)](https://shonzinger.com/lab/#197)

## Reading the experiment

The horizontal axis is normalized time. The plotted series are Input, Pickup (relative). Change the scenario to compare runs at the same position. The table uses the full calculation before display sampling.

| Scenario | peak percent | residual |
| --- | ---: | ---: |
| Shunt 0.1 | 2.15856 | 2.25128e-05 |
| Shunt 1 | 1.07216 | 9.19903e-05 |
| Shunt 4 | 0.362709 | 0.000117721 |

## Reproduce and check

Run these commands from this directory in a Python 3.13 virtual environment.

```sh
python3 -m pip install -r requirements.txt
python3 study.py > run.json
```

[The calculation](study.py) uses a fixed seed where randomness is involved. The script checks the numerical conditions below before exporting the curves. A failed assertion stops the run.

- `min(np.linalg.eigvalsh(C))>0 and max(abs(pickup))<1`

## Scope

Normalized electrostatic equivalent only. Magnetic coupling, breakdown and immunity ratings are outside scope. This is an educational model for study 197.
