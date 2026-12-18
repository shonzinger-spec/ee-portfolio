# Single-line outage screening

## In plain words

**What happens when one branch disappears from a large grid?**

1. Remove each of 411 branches in turn from the PYPOWER 300-bus test case.
2. Separate disconnected networks with a graph search, then solve connected cases by fast decoupled AC power flow.
3. Inspect extrema for converged cases and count islands and solver failures separately. Both scenarios split the network in 89 cases. At full demand, 16 additional cases remained unresolved.

**[Explore the interactive trace ↗](https://shonzinger.com/lab/#123)** · [Run data](../docs/data/123.json)

[![Single-line outage screening](../docs/motion/123.gif)](https://shonzinger.com/lab/#123)

## Reading the experiment

The horizontal axis is outage index. The plotted series are Lowest voltage, Highest voltage (pu). Change the scenario to compare runs at the same position. The table uses the full calculation before display sampling.

| Scenario | islands | solved | unresolved |
| --- | ---: | ---: | ---: |
| 100% load | 89 | 306 | 16 |
| 95% load | 89 | 309 | 13 |

## Reproduce and check

Run these commands from this directory in a Python 3.13 virtual environment.

```sh
python3 -m pip install -r requirements.txt
python3 study.py > run.json
```

[The calculation](study.py) uses a fixed seed where randomness is involved. The script checks the numerical conditions below before exporting the curves. A failed assertion stops the run.

- `len(rows)>200 and islands>0`

## Scope

Failure to converge does not prove voltage collapse. Branch indices start at zero. This is an educational model for study 123.
