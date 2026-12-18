# Field-dependent conduction in a phantom

## In plain words

**How does electrode spacing redistribute a field across a conductive sheet?**

1. Fix two contacts at opposite normalized potentials on an insulated square.
2. Relax the potential using face conductivities that rise with local field strength.
3. Compare the field along the contact axis and eight cells away while checking mirror symmetry. Doubling the contact separation more than halved the field at the center.

**[Explore the 3D model ↗](https://shonzinger.com/lab/#139)** · [Run data](../docs/data/139.json)

[![Field-dependent conduction in a phantom](../docs/motion/139.gif)](https://shonzinger.com/lab/#139)

Two field cuts through the sheet. Tall peaks sit near the electrodes. The sphere follows the centerline.

## Reading the experiment

The horizontal axis is column. The plotted series are Midline field, Off-axis field (relative). Change the scenario to compare runs at the same position. The table uses the full calculation before display sampling.

| Scenario | central field | residual |
| --- | ---: | ---: |
| 12 cells | 0.104337 | 0.000297021 |
| 24 cells | 0.0467321 | 0.000286551 |

## Reproduce and check

Run these commands from this directory in a Python 3.13 virtual environment.

```sh
python3 -m pip install -r requirements.txt
python3 study.py > run.json
```

[The calculation](study.py) uses a fixed seed where randomness is involved. The script checks the numerical conditions below before exporting the curves. A failed assertion stops the run.

- `np.max(abs(p+p[:,::-1]))<1e-8 and abs(p).max()<=1`

## Scope

Two-dimensional synthetic material only. No biological response or treatment planning. This is an educational model for study 139.
