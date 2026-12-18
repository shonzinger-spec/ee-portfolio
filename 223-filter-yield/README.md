# Sallen–Key production yield

## In plain words

**How much does the corner move across a production batch?**

1. Draw eight independent resistor and capacitor errors per board.
2. Write two buffered Sallen–Key stages per sample into one ngspice deck and sweep all 1,000 boards together.
3. Compare the lower tail with the median and count boards within 1 dB of nominal at 1 kHz. Increasing component spread from 1% to 5% pushed 121 of 1,000 boards outside the gain band.

**[Explore the interactive trace ↗](https://shonzinger.com/lab/#223)** · [Run data](../docs/data/223.json)

[![Sallen–Key production yield](../docs/motion/223.gif)](https://shonzinger.com/lab/#223)

## Reading the experiment

The horizontal axis is frequency (hz). The plotted series are Median, 5th percentile (dB). Change the scenario to compare runs at the same position. The table uses the full calculation before display sampling.

| Scenario | yield percent |
| --- | ---: |
| 1% sigma | 100 |
| 5% sigma | 87.9 |

## Reproduce and check

Run these commands from this directory in a Python 3.13 virtual environment. Install ngspice and put it on PATH before running.

```sh
python3 -m pip install -r requirements.txt
python3 study.py > run.json
```

[The calculation](study.py) uses a fixed seed where randomness is involved. The script checks the numerical conditions below before exporting the curves. A failed assertion stops the run.

- `abs(mid[40]-nominal)<.2 and mid[-1]<-65`

## Scope

Ideal unity buffers omit amplifier bandwidth and correlated component lots. This is an educational model for study 21.
