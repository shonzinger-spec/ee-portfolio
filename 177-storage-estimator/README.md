# Battery charge and resistance tracking

## In plain words

**Can terminal voltage reveal charge while a battery warms up?**

1. Create alternating current blocks and evolve charge, resistive heating and cooling.
2. Propagate separate scalar filters for charge and resistance through a nonlinear open-circuit voltage curve.
3. Compare estimated charge with hidden truth after starting ten percentage points low. Stronger cooling reduced the final simulated cell temperature by nearly 8 °C.

**[Explore the interactive trace ↗](https://shonzinger.com/lab/#177)** · [Run data](../docs/data/177.json)

[![Battery charge and resistance tracking](../docs/motion/177.gif)](https://shonzinger.com/lab/#177)

## Reading the experiment

The horizontal axis is time (s). The plotted series are Reference, Estimated (%). Change the scenario to compare runs at the same position. The table uses the full calculation before display sampling.

| Scenario | temperature C | estimated mohm | actual mohm |
| --- | ---: | ---: | ---: |
| Cooling 0.002 | 33.7384 | 12.5906 | 12.8147 |
| Cooling 0.02 | 25.9596 | 14.6473 | 14.7405 |

## Reproduce and check

Run these commands from this directory in a Python 3.13 virtual environment.

```sh
python3 -m pip install -r requirements.txt
python3 study.py > run.json
```

[The calculation](study.py) uses a fixed seed where randomness is involved. The script checks the numerical conditions below before exporting the curves. A failed assertion stops the run.

- `abs(soc-estimate)<.03 and R>0`

## Scope

Single lumped cell with shared voltage innovations and approximate independent covariances. This is an educational model for study 177.
