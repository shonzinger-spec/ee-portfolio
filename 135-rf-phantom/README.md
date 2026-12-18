# RF absorption in a layered phantom

## In plain words

**How does a lossy inclusion change the path of an RF pulse?**

1. Divide a synthetic dielectric slab into cells and add a more conductive inner layer.
2. Alternate staggered electric and magnetic field updates while a Gaussian-windowed wave enters from the left.
3. Compare accumulated conductivity-weighted field energy with the largest field reached at each depth. The inner layer’s share of accumulated loss rose from 58% to 85% as conductivity increased.

**[Explore the 3D model ↗](https://shonzinger.com/lab/#135)** · [Run data](../docs/data/135.json)

[![RF absorption in a layered phantom](../docs/motion/135.gif)](https://shonzinger.com/lab/#135)

The slab shows the depth profile of absorbed energy. The gold cursor marks the selected cell.

## Reading the experiment

The horizontal axis is depth (cells). The plotted series are Accumulated loss, Field envelope (relative). Change the scenario to compare runs at the same position. The table uses the full calculation before display sampling.

| Scenario | layer fraction |
| --- | ---: |
| Loss 0.008 | 0.575228 |
| Loss 0.05 | 0.849098 |

## Reproduce and check

Run these commands from this directory in a Python 3.13 virtual environment.

```sh
python3 -m pip install -r requirements.txt
python3 study.py > run.json
```

[The calculation](study.py) uses a fixed seed where randomness is involved. The script checks the numerical conditions below before exporting the curves. A failed assertion stops the run.

- `0<peak[280]<peak[85]<2 and min(heat)>=0`

## Scope

One-dimensional normalized FDTD with reflecting ends. This cannot predict human exposure. This is an educational model for study 135.
