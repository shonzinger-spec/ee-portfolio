# SPICE transient reflection analyzer (Prompt 160)

## In plain words

A voltage probe on a transmission line sees the sum of waves traveling in both directions. This tool combines voltage and current at the same reference plane to separate the incident wave from the part returning from the load.

**[Open the interactive 3D view and traces ↗](https://shonzinger-spec.github.io/ee-portfolio/#160)** · [View the source data](output/analysis/reflection_analysis.csv)

The two markers compare incident and reflected waveforms on a schematic line.

[![Transmission line reflections · Incident and Reflected · Time (s)](../docs/motion/160.gif)](https://shonzinger-spec.github.io/ee-portfolio/#160)

**Reading the results**

Compare the two waveforms around a transition. Their relative size and timing help explain the calculated reflection coefficient. Check the incident amplitude before interpreting a ratio, since a very small denominator can exaggerate small numerical errors.

## Implementation

This simulated, open source utility post-processes transient voltage and current at a transmission-line reference plane. It decomposes incident/reflected voltage waves, computes a rolling complex least-squares reflection coefficient and VSWR, and groups threshold-violation intervals. The included ngspice case uses a 50-ohm line and a shunt capacitive breakout.

## Simulation output

![Reflection coefficient and standing wave ratio](output/analysis/reflection_vswr.svg)

## Run

```sh
python3 -m pip install -r requirements.txt
python3 -m pytest -q
tests/negative_gate.sh
tools/run_example.sh
```

Input CSV format is `time_s,voltage_v,current_a`, with current positive into the DUT. Adaptive SPICE timesteps are linearly resampled at the median interval before rolling analysis. The ngspice example requires ngspice on `PATH`.

## Interpretation and limits

The analysis assumes a real constant reference impedance and correctly oriented port current. VSWR is unbounded where `|Γ| >= 1`; low-incident-energy windows are masked. A single reference plane does not localize multiple discontinuities or substitute for a calibrated VNA/TDR measurement. The example is a circuit simulation and is not an SI design sign-off or compliance result.
