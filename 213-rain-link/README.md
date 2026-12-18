# E-band backhaul in rain

## In plain words

**How much does rain add to a 10 km microwave path?**

1. Sweep distance for two carriers with identical antenna assumptions.
2. Combine free-space spreading with a distance-dependent gas term and an illustrative power law for rain.
3. Read the loss at the far end and compare it with the dry case. At 25 mm/h the illustrative 70 GHz rain term added about 108 dB over the full path.

**[Explore the 3D model ↗](https://shonzinger.com/lab/#213)** · [Run data](../docs/data/213.json)

[![E-band backhaul in rain](../docs/motion/213.gif)](https://shonzinger.com/lab/#213)

The receiver moves along the path. The beam fades with 80 GHz path loss.

## Reading the experiment

The horizontal axis is distance (km). The plotted series are 70 GHz loss, 80 GHz loss (dB). Change the scenario to compare runs at the same position. The table uses the full calculation before display sampling.

| Scenario | loss70 dB | loss80 dB |
| --- | ---: | ---: |
| 0 mm/h | 153.85 | 154.01 |
| 5 mm/h | 187.199 | 190.692 |
| 25 mm/h | 261.827 | 269.016 |

## Reproduce and check

Run these commands from this directory in a Python 3.13 virtual environment.

```sh
python3 -m pip install -r requirements.txt
python3 study.py > run.json
```

[The calculation](study.py) uses a fixed seed where randomness is involved. The script checks the numerical conditions below before exporting the curves. A failed assertion stops the run.

- `np.all(np.diff(a)>0) and np.all(np.diff(b)>0)`

## Scope

Uniform weather and illustrative coefficients exclude local climate statistics and availability guarantees. This is an educational model for study 213.
