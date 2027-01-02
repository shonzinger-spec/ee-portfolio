# SiC traction inverter gate-resistance optimizer

## In plain words

**How much switching speed should an inverter trade for lower voltage spikes?**

1. The model repeats the same switching with different resistors in the transistor's gate circuit.
2. For each resistor it estimates transition speed, peak device voltage and energy lost during switching and conduction.
3. Compare the loss curve with the limits for voltage and for its speed. The setting with the lowest loss makes the largest spike, so the best one is the smallest resistor that still keeps both limits.

**[Explore the simulation in Signal Lab ↗](https://shonzinger-spec.github.io/ee-portfolio/#178)** · [View the plotting code](scripts/plot_results.py)

[![SiC gate resistance · Peak Vds · Gate resistance (Ω)](../docs/motion/178.gif)](https://shonzinger-spec.github.io/ee-portfolio/#178)

**Reading the results**

| Gate resistor | Loss of the inverter | Highest voltage | Fastest voltage change |
|---|---|---|---|
| 0.5 Ω | 234 W | 988 V | 42 V/ns |
| 3.5 Ω | 312 W | 888 V | 31 V/ns |
| **10.05 Ω** | **510 W** | **840 V (limit)** | **14 V/ns** |

Here the voltage limit decides. Keeping it costs more than twice the loss of the fastest setting. The limit for speed, 100 V/ns, is never reached.

The curve of the voltage gets flat. The last 50 V of spike cost the most. In a real design, a shorter current path would be the better cure: the spike comes from its inductance.

## Implementation

This Python utility sweeps external gate resistance for a synthetic 800 V, three-phase SiC inverter with two half-bridges in parallel per phase. It reports switching, gate-drive and conduction losses over a full current wave, and the voltage spike and its speed at the peak of the wave. The bundled parameter set is illustrative and is not fitted to a vendor device.

## Simulation output

**Recreate the plot** · Install the project dependencies and Matplotlib, then run `python3 scripts/plot_results.py` from this folder.

![Gate resistance sweep](docs/img/gate_resistance_sweep.png)

## Run

```sh
python3 -m pip install -r requirements.txt
python3 -m pytest -q
python3 optimizer.py --out output/demo
tests/negative_gate.sh   # breaks 20 rules one at a time
```

The program writes `sweep.csv`, `turn_off.csv`, `summary.json` and a figure. Use `--config` for other values; unknown names are refused. If no resistor keeps both limits, it says so.

## Limitations

This is an educational screening example, not a double-pulse-test substitute, validated SPICE/EMT model, gate-driver design approval, inverter validation, or safety/certification result. The model omits voltage-dependent output capacitance, temperature, measured recovery, common-source inductance, dead time and ringing of the gate. The selected resistor is only the best one for these assumptions and limits. See the [model notes](docs/model.md), [review record](OPUS_REVIEW_REQUIRED.md) and [verification log](docs/verification.log).

The modeling choices follow the qualitative relationship described in manufacturer guidance: external gate resistance changes transition speed and switching energy, while parasitic inductance can increase drain-voltage spikes. For practical device design, replace the synthetic inputs with measured or vendor-characterized double-pulse waveforms and extracted layout parameters, then validate on suitable hardware. See [Wolfspeed's SiC gate-driver design note](https://assets.wolfspeed.com/uploads/2025/06/Wolfspeed_PRD-09301_Gate_Driver_Design_for_SiC_Power_Modules_Application_Note.pdf) and [dynamic characterization guidance](https://www.wolfspeed.com/knowledge-center/article/dynamic-characterization-and-measurement-methods/).
