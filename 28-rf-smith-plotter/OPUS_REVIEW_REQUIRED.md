# Opus review required

Status: awaiting independent Opus verification. Review `rf_smith/design.py`, `rf_smith/plot.py`, `docs/model.md`, and `docs/verification.log`. Re-run `python3 -m pytest -q`, the isolated mutant gate, and the example CLI. Independently verify microstrip equations and branch boundary, both matching topologies and element values, complex source handling, JSON output, and Smith-chart trajectory. The 50-ohm result is an ideal mathematical synthesis only; there is no hardware or measured-performance claim.
