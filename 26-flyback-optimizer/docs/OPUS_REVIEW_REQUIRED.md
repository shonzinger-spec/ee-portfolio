# Opus review required

Status: awaiting independent Opus verification. Review `flyback_optimizer/design.py`, all example inputs, `docs/model.md`, and the CLI output. Check all units and assumptions, especially flyback flux density, air-gap sizing, Steinmetz coefficient conventions, AC copper-loss approximation, and the treatment of input voltage/duty cycle. Verify that infeasible cases fail closed and that removing the saturation gate causes the isolated negative gate to detect an invalid candidate. The bundled core and material data are illustrative only; do not infer component-level accuracy.

Re-run `python3 -m pytest -q` and `./tests/negative_gate.sh`. Record findings here before calling the project independently verified.
