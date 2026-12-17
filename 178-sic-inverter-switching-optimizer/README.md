# SiC traction inverter gate-resistance optimizer

## In plain words

**How much switching speed should an inverter trade for lower voltage spikes?**

1. The model repeats the same switching conditions with different resistors in the transistor gate circuit.
2. For each resistor it estimates transition speed, peak device voltage and energy lost during switching and conduction.
3. Compare the loss curve with the voltage and rate-of-change limits. The lowest-loss setting may create a larger transient than the study allows.

**[Explore the simulation in Signal Lab ↗](https://shonzinger-spec.github.io/ee-portfolio/#178)** · [View the plotting code](scripts/plot_results.py)

[![SiC gate resistance · Peak Vds · Gate resistance (Ω)](../docs/motion/178.gif)](https://shonzinger-spec.github.io/ee-portfolio/#178)

**Reading the results**

Follow the peak drain voltage as resistance increases, then compare those points with the loss breakdown below. The selected candidate depends on which settings satisfy the model’s voltage and slew constraints as well as their estimated losses.

## Implementation

This Python utility sweeps external gate resistance for a synthetic 800 V, three-phase SiC inverter with two interleaved lanes per phase. It reports estimated switching, gate-drive, and conduction losses together with peak drain voltage and slew rates. The bundled parameter set is illustrative and is not fitted to a vendor device.

## Simulation output

**Recreate the plot** · Install the project dependencies and Matplotlib, then run `PYTHONPATH=. python3 scripts/plot_results.py` from this folder.

![Gate resistance sweep](docs/img/gate_resistance_sweep.png)

## Run

```sh
python3 -m pip install -r requirements.txt
python3 -m pytest -q
python3 optimizer.py --out output/demo
```

The CLI writes `sweep.csv`, `transient.csv`, `summary.json`, and `tradeoff.svg`. `transient.csv` contains turn-on and numerically solved turn-off Vds/current samples for the best feasible candidate (or the lowest-loss candidate if none passes the screen). Use `--config examples/demo.json` to provide custom device, layout, or inverter values; unknown fields are rejected. If none of the swept resistances meet the configured Vds and dv/dt screens, the summary says no candidate is feasible rather than silently relaxing the limits.

## Model

The gate plateau current is estimated as `(Vdrive - Vplateau) / (Rg_external + Rdriver + Rg_internal)`. Gate-charge intervals (`Qgs/Ig` and `Qgd/Ig`) set current- and voltage-transition times. Turn-on energy is the time integral of a two-segment voltage/current overlap approximation plus a separately labeled reverse-recovery charge proxy.

For turn-off the model solves the state equations

```text
di_loop/dt = (Vbus - Rloop*i_loop - Vds) / Lcomm
dVds/dt    = (i_loop - i_device) / Coss_effective
```

with a gate-controlled linear device-current fall. It integrates `Vds * i_device` over the resulting waveform. `Coss_effective` is constant and the R-L-C loop is a reduced-order screening circuit; no vendor switching curves or measured layout extraction are used. The inverter loss scales a representative mean-absolute phase current across three phases and the configured interleaved lanes. Gate-drive loss uses `Qg * Vdrive * f_sw` per switching device; conduction loss uses an idealized sinusoidal-current RMS estimate and constant Rds(on).

## Limitations

This is an educational screening example, not a double-pulse-test substitute, validated SPICE/EMT model, gate-driver design approval, inverter validation, or safety/certification result. The model omits nonlinear Coss/Qoss, temperature-dependent device behavior, measured reverse-recovery dynamics, common-source feedback, dead-time/body-diode conduction, modulation harmonics, thermal coupling, and gate-loop ringing. The selected resistor is only the lowest modeled-loss candidate within the user-configured voltage and dv/dt limits for these assumptions.

The modeling choices follow the qualitative relationship described in manufacturer guidance: external gate resistance changes transition speed and switching energy, while parasitic inductance can increase drain-voltage spikes. For practical device design, replace the synthetic inputs with measured or vendor-characterized double-pulse waveforms and extracted layout parameters, then validate on suitable hardware. See [Wolfspeed's SiC gate-driver design note](https://assets.wolfspeed.com/uploads/2025/06/Wolfspeed_PRD-09301_Gate_Driver_Design_for_SiC_Power_Modules_Application_Note.pdf) and [dynamic characterization guidance](https://www.wolfspeed.com/knowledge-center/article/dynamic-characterization-and-measurement-methods/).
