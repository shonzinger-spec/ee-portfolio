# Identifying a resonant plant

## In plain words

**Can a noisy input-output log reveal a hidden resonance?**

1. Excite the same sampled second-order plant with either a swept tone or a binary sequence.
2. Divide the cross spectrum by input power and compare its magnitude with the known digital transfer function.
3. Read the peak and look for discrepancies where the excitation is weak. Both inputs recovered a peak near 38 Hz, within one frequency bin of the design value.

**[Explore the interactive trace ↗](https://shonzinger.com/lab/#147)** · [Run data](../docs/data/147.json)

[![Identifying a resonant plant](../docs/motion/147.gif)](https://shonzinger.com/lab/#147)

## Reading the experiment

The horizontal axis is frequency (hz). The plotted series are Estimate, Known response (dB). Change the scenario to compare runs at the same position. The table uses the full calculation before display sampling.

| Scenario | peak Hz | phase at peak deg |
| --- | ---: | ---: |
| Chirp | 38.0859 | -1.26304 |
| Binary | 38.0859 | -1.23043 |

## Reproduce and check

Run these commands from this directory in a Python 3.13 virtual environment.

```sh
python3 -m pip install -r requirements.txt
python3 study.py > run.json
```

[The calculation](study.py) uses a fixed seed where randomness is involved. The script checks the numerical conditions below before exporting the curves. A failed assertion stops the run.

- `abs(peak-38)<2`

## Scope

Synthetic linear time-invariant plant with output noise only. This is an educational model for study 147.
