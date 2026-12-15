# Opus review required

Please independently verify the wave-variable derivation, port orientation, and signs in `haptics/simulation.py`. In particular:

- Check that the master and slave port powers satisfy the documented `F*v = (a²-c²)/2` identity.
- Verify that delayed outgoing waves are accounted for exactly once as stored channel energy and that the reported energy residual does not conceal an energy source.
- Review the explicit/semi-implicit discretization and contact damping transition for numerical artifacts.
- Rerun the delay/stiffness sweep and examine `artifacts/summary.json`, `artifacts/wave_trace.csv`, and `artifacts/response.svg`.
- Check claims against the model boundary: this is a synthetic 1-DOF demonstration, not a guarantee of global stability or transparent force feedback, and not a safety-qualified industrial system.

Status: implementation checks completed by Codex; independent Opus review is pending.
