# Sensor amplifier tolerance budget

## In plain words

**How much headroom survives drift and aging?**

1. Combine an offset source with two gain resistors at each temperature from −40 to 125 °C.
2. Evaluate all eight signed corners and propagate independent one-sigma errors by root sum of squares.
3. Compare the upper corner with the statistical estimate and a seeded sample population. The ten-year allowance raised the upper corner by about 21 mV.

**[Explore the interactive trace ↗](https://shonzinger.com/lab/#159)** · [Run data](../docs/data/159.json)

[![Sensor amplifier tolerance budget](../docs/motion/159.gif)](https://shonzinger.com/lab/#159)

## Reading the experiment

The horizontal axis is temperature (°c). The plotted series are Worst corner, Three sigma (V). Change the scenario to compare runs at the same position. The table uses the full calculation before display sampling.

| Scenario | maximum V | hot sigma mV |
| --- | ---: | ---: |
| Year 0 | 2.47411 | 14.2388 |
| Year 10 | 2.49473 | 17.9027 |

## Reproduce and check

Run these commands from this directory in a Python 3.13 virtual environment.

```sh
python3 -m pip install -r requirements.txt
python3 study.py > run.json
```

[The calculation](study.py) uses a fixed seed where randomness is involved. The script checks the numerical conditions below before exporting the curves. A failed assertion stops the run.

- `np.all(corner>rss) and np.allclose(mc.std(0)*3,rss-2.4,rtol=.05)`

## Scope

Independent Gaussian variation is an assumption. Three sigma is not a guaranteed bound. This is an educational model for study 159.
