# DC traction along a 30 km corridor

## In plain words

**Where do two trains see the deepest supply dip?**

1. Move two loads between substations along a resistive 750 V corridor.
2. Assemble a nodal conductance matrix with source resistance and iterate constant-power current demands.
3. Follow the two terminal voltages as the trains approach and share a feeder. The wider spacing actually produced a slightly higher minimum because a substation sits at the midpoint where the trains meet.

**[Explore the 3D model ↗](https://shonzinger.com/lab/#161)** · [Run data](../docs/data/161.json)

[![DC traction along a 30 km corridor](../docs/motion/161.gif)](https://shonzinger.com/lab/#161)

The trains move in opposite directions along the 30 km corridor. Color encodes pickup voltage.

## Reading the experiment

The horizontal axis is time (s). The plotted series are Eastbound, Westbound (V). Change the scenario to compare runs at the same position. The table uses the full calculation before display sampling.

| Scenario | minimum V |
| --- | ---: |
| 10 km spacing | 649.122 |
| 15 km spacing | 653.645 |

## Reproduce and check

Run these commands from this directory in a Python 3.13 virtual environment.

```sh
python3 -m pip install -r requirements.txt
python3 study.py > run.json
```

[The calculation](study.py) uses a fixed seed where randomness is involved. The script checks the numerical conditions below before exporting the curves. A failed assertion stops the run.

- `min(v)>400 and max(abs(v-750+R@(power/v)))<.001`

## Scope

Nearest-node pickup and ideal bidirectional sources omit rail return detail and rectifier limits. This is an educational model for study 161.
