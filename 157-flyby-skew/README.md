# DDR fly-by timing compensation

## In plain words

**How much extra length compensates for clock flight time?**

1. Lay out eight equally spaced clock taps with individual package delays.
2. Calculate the deficit from the latest arrival and quantize each extension to the routing grid.
3. Compare residual skew with the uncorrected spread before choosing a grid. Coarsening the grid from 0.05 to 0.5 mm pushed residual skew above one picosecond.

**[Explore the 3D model ↗](https://shonzinger.com/lab/#157)** · [Run data](../docs/data/157.json)

[![DDR fly-by timing compensation](../docs/motion/157.gif)](https://shonzinger.com/lab/#157)

Each pair of posts compares original and compensated delay for one tap. Gold marks the selected tap.

## Reading the experiment

The horizontal axis is tap. The plotted series are Uncorrected, Matched (ps). Change the scenario to compare runs at the same position. The table uses the full calculation before display sampling.

| Scenario | residual ps | total added mm |
| --- | ---: | ---: |
| 0.05 mm grid | 0.285 | 218.6 |
| 0.5 mm grid | 1.25 | 219 |

## Reproduce and check

Run these commands from this directory in a Python 3.13 virtual environment.

```sh
python3 -m pip install -r requirements.txt
python3 study.py > run.json
```

[The calculation](study.py) uses a fixed seed where randomness is involved. The script checks the numerical conditions below before exporting the curves. A failed assertion stops the run.

- `np.ptp(corrected)<=6.1*grid`

## Scope

Independent delay lines represent per-device compensation. Shared trunk loading and reflections are excluded. This is an educational model for study 157.
