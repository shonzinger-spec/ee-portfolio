# Opus review required

Status: awaiting independent Opus verification. Review all RTL modules and `docs/design.md`; re-run `./scripts/run_tests.sh` and `./tests/negative_gate.sh`. Check byte ordering, S-box, ShiftRows, MixColumns, key schedule, initial/final round rules, pipeline valid alignment, and the four NIST vectors. Review the security limitations explicitly; passing vectors does not establish cryptographic side-channel or implementation security.
