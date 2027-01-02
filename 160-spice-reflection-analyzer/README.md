# SPICE transient reflection analyzer

## In plain words

**How much of a signal bounces back from the end of a line?**

1. The analyzer reads voltage and current at the same location in a circuit simulation.
2. Using the line impedance, it separates the wave moving toward the load from the wave returning to the source. It splits one full period of both into its frequencies.
3. For each frequency it shows how large the return is relative to the incident signal, and from which frequency on a limit is broken.

**[Open the interactive 3D view and traces ↗](https://shonzinger-spec.github.io/ee-portfolio/#160)** · [View the source data](output/analysis/reflection_analysis.csv)

The two markers compare incident and reflected waveforms on a schematic line.

[![Transmission line reflections · Incident and Reflected · Time (s)](../docs/motion/160.gif)](https://shonzinger-spec.github.io/ee-portfolio/#160)

**Reading the results**

The load is 50 Ω, which matches the line, but 2 pF of stray capacitance sits beside it. Slow parts of the signal do not notice the capacitor. Fast parts do: every edge sends back a short spike of up to 82 % of the step.

| Frequency | Returned voltage | Standing wave ratio |
|---|---|---|
| 0.5 GHz | 16 % | 1.4 |
| 1.0 GHz | 30 % | 1.9 |
| 1.5 GHz | 43 % | 2.5 |
| 2.5 GHz | 62 % | 4.2 |
| 4.5 GHz | 82 % | 9.9 |

The limit of 2 is broken between 1.0 and 1.5 GHz. Theory says 1.125 GHz. Over the whole signal, 9 % of the changing power comes back.

## Implementation

This simulated, open source utility post-processes transient voltage and current at a transmission-line reference plane. It separates incident and reflected waves and gives the reflection coefficient, standing wave ratio (VSWR) and load impedance at each harmonic. The included ngspice case uses a 50-ohm line and a shunt capacitive breakout.

## Simulation output

![Reflection coefficient and standing wave ratio](output/analysis/reflection.png)

## Run

```sh
python3 -m pip install -r requirements.txt
python3 -m pytest -q
tests/negative_gate.sh   # breaks 21 rules one at a time
tools/run_example.sh
```

Input CSV format is `time_s,voltage_v,current_a`, with current positive into the DUT. Give the repetition time of the signal with `--period`. The record must hold at least two periods, and the last two must be alike; otherwise the program stops and says so. The ngspice example requires ngspice on `PATH`.

## Interpretation and limits

The analysis assumes a real constant reference impedance and correctly oriented port current. Frequencies with almost no incident signal are left out. A warning appears if more power comes back than was sent, which usually means a reversed current. A single reference plane does not localize multiple discontinuities or substitute for a calibrated VNA/TDR measurement. The example is a circuit simulation and is not an SI design sign-off or compliance result.

See the [model notes](docs/model.md), [review record](OPUS_REVIEW_REQUIRED.md) and [verification log](docs/verification.log).
