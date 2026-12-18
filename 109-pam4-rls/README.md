# 56 Gb/s PAM4 decision feedback

## In plain words

**Can a receiver separate four levels after echoes smear them together?**

1. Transmit random symbols at 28 Gbaud through a three-tap channel with additive noise.
2. Train recursive least squares on 600 known symbols, then feed back sliced decisions instead of the training sequence.
3. Inspect the held-out segment and compare symbol error rates before and after equalization. Even the quieter raw channel lost almost half its symbols before equalization.

**[Explore the interactive trace ↗](https://shonzinger.com/lab/#109)** · [Run data](../docs/data/109.json)

[![56 Gb/s PAM4 decision feedback](../docs/motion/109.gif)](https://shonzinger.com/lab/#109)

## Reading the experiment

The horizontal axis is symbol index. The plotted series are Channel, Equalized (level). Change the scenario to compare runs at the same position. The table uses the full calculation before display sampling.

| Scenario | raw SER | equalized SER |
| --- | ---: | ---: |
| Noise σ 0.13 | 0.483529 | 0 |
| Noise σ 0.38 | 0.467647 | 0.0223529 |

## Reproduce and check

Run these commands from this directory in a Python 3.13 virtual environment.

```sh
python3 -m pip install -r requirements.txt
python3 study.py > run.json
```

[The calculation](study.py) uses a fixed seed where randomness is involved. The script checks the numerical conditions below before exporting the curves. A failed assertion stops the run.

- `error(dec)<error(slice_level(y))`

## Scope

Symbol-spaced samples assume a recovered clock. This is an educational model for study 109.
