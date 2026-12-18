# OFDM pilot interpolation

## In plain words

**How far apart can pilots sit before the receiver misses a fade?**

1. Insert known tones among QPSK carriers and prepend a cyclic prefix to the inverse FFT.
2. Convolve with a delayed echo, add noise and estimate complex gains between pilots.
3. Compare channel depth and symbol errors after one-tap equalization. Spacing pilots 32 tones apart left about 19% of data symbols wrong, compared with zero errors in the four-tone run.

**[Explore the interactive trace ↗](https://shonzinger.com/lab/#217)** · [Run data](../docs/data/217.json)

[![OFDM pilot interpolation](../docs/motion/217.gif)](https://shonzinger.com/lab/#217)

## Reading the experiment

The horizontal axis is subcarrier. The plotted series are Actual gain, Estimated gain (dB). Change the scenario to compare runs at the same position. The table uses the full calculation before display sampling.

| Scenario | symbol error rate | channel rmse |
| --- | ---: | ---: |
| Every 4 tones | 0 | 0.0486905 |
| Every 16 tones | 0.025 | 0.436413 |
| Every 32 tones | 0.189516 | 0.715791 |

## Reproduce and check

Run these commands from this directory in a Python 3.13 virtual environment.

```sh
python3 -m pip install -r requirements.txt
python3 study.py > run.json
```

[The calculation](study.py) uses a fixed seed where randomness is involved. The script checks the numerical conditions below before exporting the curves. A failed assertion stops the run.

- `np.allclose(np.fft.fft(y),H*tx)`

## Scope

Static multipath with synchronized frame boundaries and no oscillator drift. This is an educational model for study 217.
