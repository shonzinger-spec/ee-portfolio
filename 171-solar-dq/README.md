# Grid-following solar current control

## In plain words

**Can an inverter keep active current steady during a voltage dip?**

1. Generate balanced phase voltages with a temporary reduction in amplitude.
2. Transform to a rotating frame, apply PI current feedback with cross-coupling compensation and clip the voltage vector.
3. Watch direct current track a step while quadrature current stays near zero. Both runs settled within 0.03 A of the 30 A target despite different transient headroom.

**[Explore the interactive trace ↗](https://shonzinger.com/lab/#171)** · [Run data](../docs/data/171.json)

[![Grid-following solar current control](../docs/motion/171.gif)](https://shonzinger.com/lab/#171)

## Reading the experiment

The horizontal axis is time (ms). The plotted series are Direct, Quadrature (A). Change the scenario to compare runs at the same position. The table uses the full calculation before display sampling.

| Scenario | final direct A | peak cross A |
| --- | ---: | ---: |
| 330 V ceiling | 29.978 | 0.460717 |
| 400 V ceiling | 30.0011 | 1.18424e-16 |

## Reproduce and check

Run these commands from this directory in a Python 3.13 virtual environment.

```sh
python3 -m pip install -r requirements.txt
python3 study.py > run.json
```

[The calculation](study.py) uses a fixed seed where randomness is involved. The script checks the numerical conditions below before exporting the curves. A failed assertion stops the run.

- `np.max(np.abs(out))<50`

## Scope

Averaged converter with perfect phase knowledge and a stiff DC link. This is an educational model for study 171.
