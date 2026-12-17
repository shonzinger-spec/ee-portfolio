# Lorenz attractor Lyapunov control

## In plain words

**Can feedback through one equation settle three interacting, chaotic signals?**

1. The program first evolves the three Lorenz states without intervention so their interaction produces an irregular trajectory.
2. At 10 seconds it switches on a correction in the first equation. The correction is chosen so a combined measure of all three states decreases in the ideal model.
3. Rotate the trajectory and follow it toward the origin. A single coordinate can rise briefly even while the combined measure falls.

**[Open the interactive 3D view and traces ↗](https://shonzinger-spec.github.io/ee-portfolio/#150)** · [View the plotting code](scripts/plot_results.py)

The marker follows all three simulated states. Feedback begins at 10 seconds.

[![Lorenz attractor control · State x and State y · Time (s)](../docs/motion/150.gif)](https://shonzinger-spec.github.io/ee-portfolio/#150)

**Reading the results**

Find the change from sustained oscillation to decay in the state traces. The full figure marks when feedback begins and shows the control effort. Compare that behavior with the Lyapunov calculation that motivates the control law.

## Implementation

A simulated, open-source nonlinear control example for the Lorenz equations. It derives a state-feedback input in the x-channel that cancels the cross terms in a quadratic Lyapunov derivative, then numerically compares uncontrolled chaotic motion with controlled convergence toward the origin.

```bash
python -m pip install -r requirements.txt
python -m lorenz --scenario examples/lorenz.json --output output/demo
python -m unittest discover -s tests -v
bash tests/negative_gate.sh
```

The analytical negative-definite derivative applies to the continuous, unsaturated controller and exact model. The RK4 trace is a numerical demonstration. This is not a physical satellite model or a hardware control design. See [model and proof](docs/model.md), [verification log](docs/verification.log), and [Opus review checklist](OPUS_REVIEW_REQUIRED.md).

## Simulation output

**Recreate the plot** · Install the project dependencies and Matplotlib, then run `PYTHONPATH=. python3 scripts/plot_results.py` from this folder.

![Lorenz control](docs/img/lorenz_control.png)
