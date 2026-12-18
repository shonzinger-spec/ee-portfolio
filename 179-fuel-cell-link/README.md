# Interleaved fuel-cell boost link

## In plain words

**How does interleaving change ripple at a fuel-cell interface?**

1. Approximate stack polarization with activation and ohmic drops.
2. Integrate two switched inductors into a shared DC capacitor feeding a constant-power bridge surrogate.
3. Compare input ripple for coincident carriers and half-cycle separation. Half-cycle spacing cut final-cycle ripple from about 18 A to 1.6 A while leaving bus voltage nearly unchanged.

**[Explore the interactive trace ↗](https://shonzinger.com/lab/#179)** · [Run data](../docs/data/179.json)

[![Interleaved fuel-cell boost link](../docs/motion/179.gif)](https://shonzinger.com/lab/#179)

## Reading the experiment

The horizontal axis is time (ms). The plotted series are Stack, DC link (V). Change the scenario to compare runs at the same position. The table uses the full calculation before display sampling.

| Scenario | last cycle ripple A | final bus V |
| --- | ---: | ---: |
| 0 cycle offset | 17.9482 | 362.547 |
| 0.5 cycle offset | 1.63456 | 362.261 |

## Reproduce and check

Run these commands from this directory in a Python 3.13 virtual environment.

```sh
python3 -m pip install -r requirements.txt
python3 study.py > run.json
```

[The calculation](study.py) uses a fixed seed where randomness is involved. The script checks the numerical conditions below before exporting the curves. A failed assertion stops the run.

- `300<bus<420 and min(amps)>=0`

## Scope

Ideal switches with a resistive loss term. The AC bridge is represented by its power demand. This is an educational model for study 179.
