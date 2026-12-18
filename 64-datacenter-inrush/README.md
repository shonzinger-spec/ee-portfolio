# Transformer switching sweep

## In plain words

**Can a simulated transformer distinguish different switching histories?**

1. Generate 36 ngspice decks covering twelve closing angles and three preconditioning settings.
2. Measure peak winding current and estimate terminal voltage sag after each reclosure.
3. Switch between histories. Their identical peak curves expose a limitation of this core model.

**[Explore the interactive trace ↗](https://shonzinger.com/lab/#64)** · [Run data](../docs/data/64.json)

[![Transformer switching sweep](../docs/motion/64.gif)](https://shonzinger.com/lab/#64)

Python deck generator and ngspice runner for an illustrative 2.5 MVA, 13.8 kV / 480 V delta–wye transformer. The three-phase winding and XSPICE hysteresis-core network are simulated in ngspice; closure phase and imposed residual-flux proxy are swept and reported as CSV.

## Run

Requires Python 3.10+, ngspice built with XSPICE, and matplotlib for the optional plot.

```sh
python3 -m inrush --out output --ngspice ngspice --cases 4
python3 -m unittest discover -s tests -v
```

`--cases 4` runs a compact smoke sweep; omit it to run all 36 combinations (12 closure angles × 3 residual-state proxies). Simulation logs and generated decks are retained under the output directory. The run emits `sweep.csv` and `sag_heatmap.svg`.

## Model limits

This is a transparent educational equivalent circuit, not a manufacturer model, protection study, or design recommendation. The XSPICE mode-2 core is a generic hysteresis macromodel, not a validated implementation of Chan's model. Its B/H arrays and limits are illustrative assumptions; the residual-state sweep changes the preconditioning-open instant, not a calibrated remanent-flux value. The present sweep produces identical current/sag values for the three residual settings and only two distinct values across closure angles, so its sweep map is a software demonstration and is not yet a physically discriminating result. Source impedance, leakage, core geometry, load, and winding resistance are assumptions. Voltage sag is calculated from modeled primary winding terminal voltages, not a site distribution bus. See `docs/model.md` before interpreting any number.
