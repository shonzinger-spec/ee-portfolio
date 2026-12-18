# Differential microstrip geometry

## In plain words

**Which width gives a 100 Ω pair at a given gap?**

1. Sweep copper width over a 0.18 mm dielectric using an assumed 10 GHz permittivity.
2. Estimate single-ended impedance from effective permittivity and apply a gap-dependent coupling factor.
3. Read the crossing and count widths inside the one-percent band. At a wider gap the weaker coupling requires wider strips to bring impedance back down.

**[Explore the 3D model ↗](https://shonzinger.com/lab/#151)** · [Run data](../docs/data/151.json)

[![Differential microstrip geometry](../docs/motion/151.gif)](https://shonzinger.com/lab/#151)

Strip width follows the cursor. Select a scenario to change the gap. Thickness is exaggerated.

## Reading the experiment

The horizontal axis is width (mm). The plotted series are Differential, Target (Ω). Change the scenario to compare runs at the same position. The table uses the full calculation before display sampling.

| Scenario | width mm | samples in band |
| --- | ---: | ---: |
| 0.1 mm gap | 0.214 | 9 |
| 0.2 mm gap | 0.284 | 10 |
| 0.35 mm gap | 0.34 | 12 |

## Reproduce and check

Run these commands from this directory in a Python 3.13 virtual environment.

```sh
python3 -m pip install -r requirements.txt
python3 study.py > run.json
```

[The calculation](study.py) uses a fixed seed where randomness is involved. The script checks the numerical conditions below before exporting the curves. A failed assertion stops the run.

- `np.all(np.diff(z)<0) and min(abs(z-100))<.2`

## Scope

Quasi-static thin-copper approximation excludes dispersion and roughness. This is an educational model for study 151.
