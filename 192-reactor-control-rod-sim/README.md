# Reactor point-kinetics and rod-control simulation

## In plain words

**How does a simulated control rod respond when the requested power falls?**

1. A numerical model links neutron population and temperature changes. A sampled controller compares the model response with a lower target.
2. The controller requests changes in rod position, which are represented in discrete steps. A comparison run holds the rod stationary.
3. Compare the two normalized responses after the target change. The held rod leaves the model at full power, so the whole difference comes from the controller.

**[Open the interactive 3D view and traces ↗](https://shonzinger-spec.github.io/ee-portfolio/#192)** · [View the plotting code](scripts/plot_results.py)

Rod travel follows the simulated control position with an exaggerated display scale.

[![Point kinetics model · Controlled flux and Rod held · Time (s)](../docs/motion/192.gif)](https://shonzinger-spec.github.io/ee-portfolio/#192)

**Reading the results**

At three seconds the target falls from 1.0 to 0.8 per unit. Compare the two normalized response curves after that point. The experiment illustrates feedback behavior in a reduced model and provides no operating guidance for a physical plant.

## Implementation

This Python project couples six-group point kinetics to two lumped temperature-deviation states and a sampled LQI feedback controller. The synthetic event at 3 s changes the commanded normalized neutron-flux target from 1.0 pu to 0.8 pu. Rod motion is represented as rate-limited, travel-limited, quantized stepper movement. The nonlinear kinetics are integrated with SciPy's stiff Radau solver between controller updates.

## Simulation output

**Recreate the plot** · Install the project dependencies and Matplotlib, then run `PYTHONPATH=. python3 scripts/plot_results.py` from this folder.

![Control transient](docs/img/control_transient.png)

## Run

Python 3.10+ with NumPy, SciPy, and Matplotlib:

```sh
python3 -m pip install -r requirements.txt
python3 -m pytest -q
bash tests/negative_gate.sh
python3 reactor.py --out output/demo
```

The tool writes `transient.csv`, `summary.json`, and `control_transient.svg`. Summary metrics include post-event tracking error and settling, flux range, reactivity, lumped temperature deviations, and rod travel. The rod-held case is included in JSON as a simple comparison.

In the default synthetic run, the controller enters and stays within 0.02 pu of the 0.8 pu target 1.45 s after the step. The modeled flux falls no lower than 0.795 pu; peak absolute modeled reactivity is 0.00115. The rod then follows the slow temperature change with occasional single steps. The rod-held comparison remains at 1.0 pu, leaving 0.2 pu final target error. These values are a software demonstration for these chosen equations and parameters only.

## Equations and assumptions

Normalized neutron flux `n` is modeled with six delayed-neutron precursor groups:

`dn/dt = ((rho - beta)/Lambda) n + sum(lambda_i * C_i)`

`dC_i/dt = beta_i/Lambda * n - lambda_i * C_i`

The nominal state is `n=1`, `rho=0`, and `C_i=beta_i/(Lambda*lambda_i)`. Reactivity combines rod worth and negative fuel/coolant temperature coefficients. Fuel and coolant are each one first-order temperature-deviation state, with illustrative gain/time-constant and coupling parameters. The controller gain comes from a discretized linearization and a discrete LQI design; the simulation plant remains nonlinear. The error integral is held while the rod moves at full speed or sits at the end of its travel, and the rod rests while flux is within 0.004 pu of the target. State scaling, rod travel/rate, and step quantization are explicit in code.

The delayed-neutron groups use a representative six-group thermal-fission U-235 set with total beta 0.0065; this does not identify a real reactor fuel loading. [IAEA reactor kinetics material](https://www-pub.iaea.org/MTCD/Publications/PDF/TE-2024web.pdf#page=75) describes the one-point kinetics equations and precursor groups. A historical [NASA technical report](https://ntrs.nasa.gov/api/citations/19710026346/downloads/19710026346.pdf#page=11) tabulates a representative six-group U-235 set. The fuel/coolant, reactivity-feedback, rod-worth, and controller parameters here are synthetic teaching inputs, not borrowed plant constants.

## Scope limits

This is a normalized, single-point educational simulation, not a reactor-specific model or a nuclear control design. It omits spatial flux shape, fuel composition/burnup, xenon and other poisons, detailed thermal hydraulics, pressure/flow/boiling, nonlinear rod-worth curves and bank interactions, electromagnetic drive physics, detector/sensor models, independent protection systems, and validated plant data. Its stepper actuator is only a position/rate/quantization proxy. It is not suitable for operating a reactor, operator guidance, licensing, safety analysis, or design decisions. Results are synthetic and must not be interpreted as safety margins or reactor performance predictions.

## Review

See the [review record](OPUS_REVIEW_REQUIRED.md) and [verification log](docs/verification.log).
