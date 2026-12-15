# Opus review required

Status: awaiting independent Opus verification. Review `fall_fsm/detector.py`, `docs/model.md`, and `docs/verification.log`. Re-run `python3 -m pytest -q`, `./tests/negative_gate.sh`, and the CLI. Check state transitions, unit conversions, synthetic confusion metrics, and the known dropped-device false alarm. This is a toy synthetic classifier, not an emergency, medical-grade, or clinically validated detector.
