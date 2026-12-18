# Three-day thermal dispatch

## In plain words

**When is it worth keeping a second generator online?**

1. Create 72 hourly demands with an evening peak, a feeder cap and a required reserve margin.
2. Choose binary online and startup states alongside continuous generator output by mixed-integer optimization.
3. Check power balance and inspect how two-hour downtime and three-hour minimum runs shift startup costs. The higher reserve requirement raised the modeled cost by 4,987 because more capacity had to stay available.

**[Explore the interactive trace ↗](https://shonzinger.com/lab/#127)** · [Run data](../docs/data/127.json)

[![Three-day thermal dispatch](../docs/motion/127.gif)](https://shonzinger.com/lab/#127)

## Reading the experiment

The horizontal axis is hour. The plotted series are Base unit, Peaker (MW). Change the scenario to compare runs at the same position. The table uses the full calculation before display sampling.

| Scenario | cost | starts |
| --- | ---: | ---: |
| 5 MW reserve | 128405 | 4 |
| 22 MW reserve | 133392 | 5 |

## Reproduce and check

Run these commands from this directory in a Python 3.13 virtual environment.

```sh
python3 -m pip install -r requirements.txt
python3 study.py > run.json
```

[The calculation](study.py) uses a fixed seed where randomness is involved. The script checks the numerical conditions below before exporting the curves. A failed assertion stops the run.

- `sol.success and np.allclose((P@sol.x).sum(0),demand)`

## Scope

Both machines begin offline with no ramp limits or terminal obligation. This is an educational model for study 127.
