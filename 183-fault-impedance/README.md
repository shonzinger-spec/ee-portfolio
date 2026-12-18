# Network impedance and fault exposure

## In plain words

**Why does fault location change the current seen by a source?**

1. Construct a three-node network from normalized branch impedances.
2. Invert its nodal matrix to find driving-point impedances and vary the resistance across a fault.
3. Compare prospective currents and a fixed-duration squared-current integral. Doubling feeder length reduced the remote exposure proxy by about 46% while leaving the near bus unchanged.

**[Explore the interactive trace ↗](https://shonzinger.com/lab/#183)** · [Run data](../docs/data/183.json)

[![Network impedance and fault exposure](../docs/motion/183.gif)](https://shonzinger.com/lab/#183)

## Reading the experiment

The horizontal axis is fault resistance (pu). The plotted series are Near bus, Remote bus (pu). Change the scenario to compare runs at the same position. The table uses the full calculation before display sampling.

| Scenario | remote I2t proxy |
| --- | ---: |
| Feeder ×1 | 2.46914 |
| Feeder ×2 | 1.34228 |

## Reproduce and check

Run these commands from this directory in a Python 3.13 virtual environment.

```sh
python3 -m pip install -r requirements.txt
python3 study.py > run.json
```

[The calculation](study.py) uses a fixed seed where randomness is involved. The script checks the numerical conditions below before exporting the curves. A failed assertion stops the run.

- `np.all(current[0]>current[2]) and np.allclose(Z@Y,np.eye(3))`

## Scope

Synthetic per-unit illustration only. No arc-flash energy, PPE selection or standards compliance calculation. This is an educational model for study 183.
