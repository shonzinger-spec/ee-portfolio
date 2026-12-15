# Lorenz attractor Lyapunov control

A simulated, open-source nonlinear control example for the Lorenz equations. It derives a state-feedback input in the x-channel that cancels the cross terms in a quadratic Lyapunov derivative, then numerically compares uncontrolled chaotic motion with controlled convergence toward the origin.

```bash
python -m pip install -r requirements.txt
python -m lorenz --scenario examples/lorenz.json --output output/demo
python -m unittest discover -s tests -v
bash tests/negative_gate.sh
```

The analytical negative-definite derivative applies to the continuous, unsaturated controller and exact model. The RK4 trace is a numerical demonstration. This is not a physical satellite model or a hardware control design. See [model and proof](docs/model.md), [verification log](docs/verification.log), and [Opus review checklist](OPUS_REVIEW_REQUIRED.md).
