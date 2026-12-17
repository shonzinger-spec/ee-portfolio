# Cascaded two-tank level/flow simulation (simulated, open source)

## In plain words

**Why does the second tank keep filling after the inlet valve changes?**

1. Water entering the first tank changes its level and therefore the rate at which water reaches the second tank.
2. A slower controller watches the downstream level and requests a flow. A faster controller adjusts the inlet to achieve that request.
3. Follow a change through both levels. Water stored upstream explains why a quick inlet correction can take much longer to appear downstream.

**[Open the interactive 3D view and traces ↗](https://shonzinger-spec.github.io/ee-portfolio/#98)** · [View the plotting code](scripts/plot_results.py)

Water heights track the two simulated tank levels on a common scale.

[![Cascaded tank levels · Tank 1 and Tank 2 · Time (s)](../docs/motion/98.gif)](https://shonzinger-spec.github.io/ee-portfolio/#98)

**Reading the results**

Compare when each tank first responds to the command. The lag between the curves explains why the outer controller cannot correct the final level immediately. The fixed-level scenario isolates the effect of changing supply head while holding the target fixed.

## Implementation

Prompt 98: a nonlinear mass-balance model of two connected reservoirs, controlled by a fast inner inlet-flow PI and slower outer tank-level PID. The outer loop produces the inner-loop flow setpoint; the inner loop adjusts a first-order valve actuator whose flow changes with valve opening and available pressure head. Both tanks are integrated with fixed-step RK4. The CLI writes per-scenario CSV trajectories, JSON metrics, and response plots.

## Simulation output

**Recreate the plot** · Install the project dependencies and Matplotlib, then run `PYTHONPATH=. python3 scripts/plot_results.py` from this folder.

![Fixed level with supply head disturbance](docs/img/fixed_level_with_supply_head_disturbance.png)

![Level step and supply head disturbance](docs/img/level_step_and_supply_head_disturbance.png)

## Run

```bash
python -m pip install -r requirements.txt
MPLCONFIGDIR=/tmp/tanks-mpl PYTHONPATH=. python -m tankcascade --output output
MPLCONFIGDIR=/tmp/tanks-mpl PYTHONPATH=. pytest -q
bash tests/negative_gate.sh
```

Edit [examples/cascade.json](examples/cascade.json) to change plant parameters, controller gains, level schedules, or supply-head disturbances. The example runs a level setpoint step and a separate fixed-level disturbance case.

The plant parameters and tuning are synthetic and not fitted to an industrial process. This is a simulation only, with no pump curves, pipe inertance, vapor/cavitation model, sensor noise, actuator stiction, or hardware. Results do not establish controller stability or process performance beyond the shown scenarios. **Opus review is pending.** See [model notes](docs/model.md), [verification log](docs/verification.log), and [review checklist](OPUS_REVIEW_REQUIRED.md).
