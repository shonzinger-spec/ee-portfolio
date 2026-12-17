# Transformer inrush and tap sag

## In plain words

**Why do nearby loads see a voltage dip when a transformer first switches on?**

1. A circuit simulation closes a breaker at several points in the supply cycle while accounting for magnetism already present in the transformer core.
2. Some combinations push the core into saturation and produce a large startup current. That current causes a voltage drop across the shared supply path.
3. Compare the first current peaks with the lowest voltage at each nearby tap. Changing only the closing instant separates this effect from a change in load.

**[Open the interactive 3D view and traces ↗](https://shonzinger-spec.github.io/ee-portfolio/#186)** · [View the plotting code](scripts/plot_results.py)

Winding colors follow the two phase currents during startup, from blue through teal to orange.

[![Transformer inrush · Phase A and Phase B · Time (s)](../docs/motion/186.gif)](https://shonzinger-spec.github.io/ee-portfolio/#186)

**Reading the results**

Compare the first current peaks on phases A and B. The sweep below repeats the experiment at other closing angles and records the voltage sag at nearby taps. The reported values depend on the assumed residual flux and core model.

## Implementation

Educational Ngspice model of energizing a nominal 2.5 MVA, 13.8 kV delta / 480 V grounded-wye transformer from a distribution line that also feeds parallel tap loads. It sweeps breaker closing point-on-wave, starts the core at a residual flux, represents saturation with a smooth magnetizing curve, and reports (a) winding inrush current and (b) the voltage sag the inrush causes on the line taps. It is not a design, utility-planning or compliance study.

## Simulation output

**Recreate the plot** · Run the default ngspice sweep below in a path without spaces, then run `PYTHONPATH=. python3 scripts/plot_results.py` from this folder.

![Inrush waveforms](docs/img/inrush_waveforms.png)

![Inrush sweep](docs/img/inrush_sweep.png)

## Run

Requirements: Python 3.10+, Ngspice 40+ (tested with Ngspice 47), NumPy, and Matplotlib.

```sh
python3 -m pip install -r requirements.txt
python3 -m pytest -q
python3 inrush.py --out output/demo --work-dir output/ngspice
```

Use `--angles 0,30,60,90,120,150` to choose another closing-angle sweep and `--ngspice /path/to/ngspice` when the executable is not on `PATH`. `--residual-pu X` overrides the 0.8 pu residual flux. The CLI prints a per-angle table and writes `tap_sag.csv`, `summary.json`, and `inrush_sweep.svg`; the work directory contains generated netlists, traces, and simulator logs.

## Model and units

Topology (per phase branch, positive-sequence equivalent; each branch is modeled at the 13.8 kV winding voltage, so tap voltages are on a 13.8 kV line-voltage-equivalent base, not phase-to-neutral):

source -> source impedance -> **line node** -> serial feeder segments -> tap 1, tap 2, tap 3 (each with a resistive load in parallel on the line)

The transformer breaker connects the winding to the **line node**, upstream of all three taps, so the inrush flows only through the shared source impedance and the taps see it as a common sag. The transformer keeps its own reflected resistive load. The taps are live before the breaker closes (the simulation runs 3 cycles before closing).

Per-unit reasoning. Winding base: Zbase = 13.8 kV^2 / (2.5 MVA / 3) = 228.5 ohm, Lbase = 0.6062 H at 60 Hz, rated winding current 60.39 A rms (85.40 A peak). Peak current in pu is peak A divided by the rms rating. Defaults, from `derive_params.py` in `docs/verification.log`:

| Parameter | Value | pu on winding base |
|---|---|---|
| Air-core / saturated magnetizing inductance | 0.15 H | 0.2474 |
| Leakage inductance | 0.035 H | 0.0577 |
| Source inductance (stiff utility source) | 0.006 H | 0.0099 |
| Source resistance | 0.2 ohm | 0.0009 |
| Winding resistance | 1.14 ohm | 0.0050 |
| Feeder segment per tap (primary side) | 5 ohm, 0.005 H | 0.0219 (R), 0.0082 (X as L) |

Tap loads are resistors of 1096.9 ohm each; the transformer's own load is 281.3 ohm. Both are sized as load fraction x per-winding rating / power factor. Load current at steady state is therefore 69.0 A peak.

The flux state is the integral of the core voltage. A second state follows it with a time constant derived from the hysteresis width, as a rate-dependent loop proxy (not Preisach/Jiles-Atherton, no fitted material data). The magnetizing current is `g(flux) - g(residual)*(1 - gate)`: before the breaker closes the current is zero at the residual-flux point (the earlier version forced current through the open breaker, which produced kilovolt-level nonsense), and when the breaker closes the offset is released over its 20 microsecond gate ramp, after which the plain static curve applies and DC flux offset decays through the circuit resistance. The knee is rounded for numerical convergence.

**Sag definition.** For each tap, sag = (pre-close one-cycle RMS - minimum one-cycle RMS after closing) / pre-close RMS. The pre-close RMS is the last full cycle before closing, so steady-state regulation (feeder drop) is excluded. The simulation runs 2.0 s so that the inrush decays and the last cycle is a settled reference.

## Results (Ngspice 47, from `docs/verification.log`)

Rated winding current 60.39 A rms. Steady load peak 69.0 A. Voltage bound used by the tests: 29274 V (1.5 x the 13.8 kV peak); the largest tap peak is 19243 V and the largest core-node voltage is 19354 V. The current through the open breaker before closing is at most 1.95e-05 A.

Residual flux 0.8 pu (default):

| Closing angle (deg) | Peak A | Peak pu | Pre-close tap RMS (V, lowest tap) | Min tap RMS (V) | Max tap sag (%) |
|---|---|---|---|---|---|
| 0, 60, 120 | 414.7 | 6.87 | 13422.0 | 13064.1 | 2.666 |
| 30, 90, 150 | 449.2 | 7.44 | 13421.3 | 13045.0 | 2.804 |

Residual flux 0 (`--residual-pu 0`):

| Closing angle (deg) | Peak A | Peak pu | Pre-close tap RMS (V, lowest tap) | Min tap RMS (V) | Max tap sag (%) |
|---|---|---|---|---|---|
| 0, 60, 120 | 204.5 | 3.39 | 13422.0 | 13259.4 | 1.212 |
| 30, 90, 150 | 239.5 | 3.97 | 13421.3 | 13234.2 | 1.395 |

The worst case (30 degrees, 0.8 pu) peaks at 449.2 A (7.44 pu), against the 69.0 A steady load peak. Its per-cycle peak decays from 449.2 A in the first cycle to 352.4 A in cycle 6, 199.3 A in cycle 21 and 69.0 A in the last cycle. Even with zero residual flux the worst case (239.5 A) is well above the steady load. For the worst case in phase C, tap 1/2/3 pre-close RMS is 13605.3 / 13482.5 / 13421.3 V (the feeder drop between taps), and every tap sags by 2.804 % because the transformer sits at the line node, so the taps see the same relative dip. After the event the taps settle at 13577.9 / 13455.4 / 13394.3 V. Sag is small because the source is stiff. These are outputs of this synthetic equivalent, not predictions for a real installation.

## Limits

This is not a full coupled delta-wye transformer: the three branches are independent, and the model omits a coupled three-limb core, delta circulating current, zero-sequence behavior, vector-group displacement, winding capacitance, measured B-H curves, frequency-dependent networks, arcing, protection and field data. Remanence is held only while the breaker is open: the magnetizing-current offset that makes the open-breaker current zero is released over the 20 microsecond gate ramp when the breaker closes, so after closing the core follows a single-valued static curve and the residual flux acts only as the initial flux. The hysteresis state is a single-time-constant proxy. Tap loads are linear resistors with no motors, capacitor banks or resonance. Tap voltages are on the 13.8 kV winding-voltage base of each branch. The default source is stiff, so the reported sag is small; a weaker source gives a larger sag (checked by the tests, not tabulated here). This is not an insulation-coordination study, utility planning result, equipment specification, or safety/compliance determination. Replace assumptions with measured transformer, source and feeder data and validate against an independent EMT model before using results for design.

Background: [Ngspice user manual](https://ngspice.sourceforge.io/docs/ngspice-43-manual.pdf) documents behavioral sources and transient analysis; a [review of transformer inrush-current mitigation](https://www.sciencedirect.com/science/article/abs/pii/S0378779623005278) discusses energization conditions including closing point-on-wave and residual flux. These sources motivate the model inputs but do not validate this implementation or its parameter values.

## Opus review required

See [OPUS_REVIEW_REQUIRED.md](OPUS_REVIEW_REQUIRED.md). This project has not yet received independent Opus review.
