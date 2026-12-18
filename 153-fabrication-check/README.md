# Copper and drill rule checks

## In plain words

**Which drawn features fail the fabricator’s limits?**

1. Parse circular apertures, a horizontal stroke, two pad flashes and matching metric drill hits.
2. Measure trace width, edge margin, ring width and hole diameter relative to board thickness.
3. Read factors below one as violations in the order listed in the code. At 0.15 mm the track, edge clearance and annular ring all fall short. Drill aspect ratio and pad spacing pass.

**[Explore the interactive trace ↗](https://shonzinger.com/lab/#153)** · [Run data](../docs/data/153.json)

[![Copper and drill rule checks](../docs/motion/153.gif)](https://shonzinger.com/lab/#153)

## Reading the experiment

The horizontal axis is feature index. The plotted series are Margin factor, Minimum (ratio). Change the scenario to compare runs at the same position. The table uses the full calculation before display sampling.

| Scenario | violations | minimum factor |
| --- | ---: | ---: |
| 0.1 mm rule | 0 | 1.25 |
| 0.15 mm rule | 3 | 0.833333 |
| 0.2 mm rule | 3 | 0.625 |

## Reproduce and check

Run these commands from this directory in a Python 3.13 virtual environment.

```sh
python3 -m pip install -r requirements.txt
python3 study.py > run.json
```

[The calculation](study.py) uses a fixed seed where randomness is involved. The script checks the numerical conditions below before exporting the curves. A failed assertion stops the run.

- `np.allclose(points[2:],np.array(re.findall(r'X([\d.]+)Y([\d.]+)',drill),float))`
- `factors[2]<factors[0]`

## Scope

Only the embedded metric 3.3 Gerber and decimal Excellon subset is supported. This is an educational model for study 153.
