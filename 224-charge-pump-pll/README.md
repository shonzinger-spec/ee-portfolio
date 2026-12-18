# 2.4 GHz synthesizer acquisition

## In plain words

**Why does the oscillator overshoot before it locks?**

1. Compare the accumulated phase of a divide-by-100 oscillator with a 24 MHz reference at each reference edge.
2. Convert signed timing error into asymmetric pump charge and update a three-capacitor passive network by backward Euler.
3. Watch the quadratic tuning law pull the oscillator toward the target and measure the residual error. The mismatched pump peaked about 1.8 MHz higher during acquisition.

**[Explore the interactive trace ↗](https://shonzinger.com/lab/#224)** · [Run data](../docs/data/224.json)

[![2.4 GHz synthesizer acquisition](../docs/motion/224.gif)](https://shonzinger.com/lab/#224)

## Reading the experiment

The horizontal axis is time (µs). The plotted series are VCO, Target (MHz). Change the scenario to compare runs at the same position. The table uses the full calculation before display sampling.

| Scenario | peak MHz | tail rms kHz |
| --- | ---: | ---: |
| 0% pump skew | 2429.33 | 0.669189 |
| 15% pump skew | 2431.09 | 0.336502 |

## Reproduce and check

Run these commands from this directory in a Python 3.13 virtual environment.

```sh
python3 -m pip install -r requirements.txt
python3 study.py > run.json
```

[The calculation](study.py) uses a fixed seed where randomness is involved. The script checks the numerical conditions below before exporting the curves. A failed assertion stops the run.

- `abs(out[-1]-2400)<.1`

## Scope

Reference-cycle averaging suppresses individual switching spurs. This is an educational model for study 25.
