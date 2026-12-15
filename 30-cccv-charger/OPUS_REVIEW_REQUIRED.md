# Opus review required

Status: awaiting independent Opus verification. Review `cccv_charger/simulation.py`, `docs/model.md`, and `docs/verification.log`. Re-run `python3 -m pytest -q`, `./tests/negative_gate.sh`, and the CLI. Independently check current/voltage limits, CC-CV blend continuity, bumpless transfer and anti-windup behavior, and whether the chosen overshoot bound is supported by the model. This is an averaged software simulation only; never infer real-cell charging safety from it.
