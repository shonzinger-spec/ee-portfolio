# Opus review required

Status: awaiting independent Opus verification. Do not describe this project as independently verified until the review is complete.

Review `opamp_model/generic_opamp.sub`, all decks under `tests/decks/`, and `docs/model_notes.md`. Independently assess whether the parameters and behavioral equations correctly represent the stated effects, whether the output stage behaves symmetrically, whether ngspice noise results support the claimed input noise density, and whether the tests catch plausible regressions. Re-run `python3 -m pytest -q` and `./tests/negative_gate.sh`. Record findings and any fixes here or in a separate review note.

Evidence: see `docs/verification.log`. Scope is simulation only; no hardware or product accuracy claims.
