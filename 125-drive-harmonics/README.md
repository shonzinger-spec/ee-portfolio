# Drive harmonics and feeder resonance

## In plain words

**Can a capacitor bank amplify distortion from a variable-speed drive?**

1. Connect two lossy inductive feeders to a shunt bank and a resistive load.
2. Inject one ampere at each test frequency and solve both complex nodal voltages.
3. Find the impedance peak and sample the fifth and seventh harmonics of 60 Hz. Raising capacitance from 100 to 500 µF moved the peak from 650 to 292 Hz, close to the fifth harmonic.

**[Explore the interactive trace ↗](https://shonzinger.com/lab/#125)** · [Run data](../docs/data/125.json)

[![Drive harmonics and feeder resonance](../docs/motion/125.gif)](https://shonzinger.com/lab/#125)

## Reading the experiment

The horizontal axis is frequency (hz). The plotted series are Drive bus, Supply bus (Ω). Change the scenario to compare runs at the same position. The table uses the full calculation before display sampling.

| Scenario | peak Hz | fifth ohm | seventh ohm |
| --- | ---: | ---: | ---: |
| 100 µF | 650 | 1.42869 | 2.67281 |
| 250 µF | 412 | 2.3712 | 12.5926 |
| 500 µF | 292 | 8.75106 | 1.4435 |

## Reproduce and check

Run these commands from this directory in a Python 3.13 virtual environment.

```sh
python3 -m pip install -r requirements.txt
python3 study.py > run.json
```

[The calculation](study.py) uses a fixed seed where randomness is involved. The script checks the numerical conditions below before exporting the curves. A failed assertion stops the run.

- `np.allclose(shunt*drive+g*supply,1)`

## Scope

Linear small-signal impedances exclude switching feedback. This is an educational model for study 125.
