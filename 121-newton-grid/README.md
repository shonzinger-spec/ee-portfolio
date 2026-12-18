# Newton power flow on 118 buses

## In plain words

**Which buses lose voltage when demand rises?**

1. Start from the IEEE 118-bus case bundled with PYPOWER and scale real and reactive loads together.
2. Build the complex admittance matrix and differentiate injected power with respect to angles and PQ magnitudes.
3. Iterate until the power mismatch vanishes, then sum both ends of every branch to measure real losses. A 20% load increase raised modeled branch losses from 132 to 239 MW.

**[Explore the interactive trace ↗](https://shonzinger.com/lab/#121)** · [Run data](../docs/data/121.json)

[![Newton power flow on 118 buses](../docs/motion/121.gif)](https://shonzinger.com/lab/#121)

## Reading the experiment

The horizontal axis is bus. The plotted series are Voltage, Nominal (pu). Change the scenario to compare runs at the same position. The table uses the full calculation before display sampling.

| Scenario | loss MW | max mismatch pu | iterations |
| --- | ---: | ---: | ---: |
| 100% load | 132.478 | 1.57361e-12 | 3 |
| 120% load | 239.225 | 9.64157e-14 | 4 |

## Reproduce and check

Run these commands from this directory in a Python 3.13 virtual environment.

```sh
python3 -m pip install -r requirements.txt
python3 study.py > run.json
```

[The calculation](study.py) uses a fixed seed where randomness is involved. The script checks the numerical conditions below before exporting the curves. A failed assertion stops the run.

- `max(abs(rhs))<1e-8 and loss>0`

## Scope

Fixed PV setpoints ignore generator reactive limits. This is an educational model for study 121.
