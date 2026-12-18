# Multi-detector pulse fusion

## In plain words

**Can several counters distinguish a shared pulse burst from one noisy sensor?**

1. Generate independent Poisson counts with a common rise and corrupt one detector briefly.
2. Take a spatial median, then smooth across five bins to reject isolated spikes.
3. Compare with the known source and measure error against a simple average. Seven detectors reduced fused RMS error to roughly one count per bin.

**[Explore the interactive trace ↗](https://shonzinger.com/lab/#193)** · [Run data](../docs/data/193.json)

[![Multi-detector pulse fusion](../docs/motion/193.gif)](https://shonzinger.com/lab/#193)

## Reading the experiment

The horizontal axis is time bin. The plotted series are Fused, Expected (counts). Change the scenario to compare runs at the same position. The table uses the full calculation before display sampling.

| Scenario | median RMSE | mean RMSE |
| --- | ---: | ---: |
| 3 counters | 1.67385 | 11.9565 |
| 7 counters | 1.11128 | 5.30813 |

## Reproduce and check

Run these commands from this directory in a Python 3.13 virtual environment.

```sh
python3 -m pip install -r requirements.txt
python3 study.py > run.json
```

[The calculation](study.py) uses a fixed seed where randomness is involved. The script checks the numerical conditions below before exporting the curves. A failed assertion stops the run.

- `rms(fused)<rms(counts.mean(0))`

## Scope

Synthetic binned events with no detector calibration or dose interpretation. This is an educational model for study 193.
