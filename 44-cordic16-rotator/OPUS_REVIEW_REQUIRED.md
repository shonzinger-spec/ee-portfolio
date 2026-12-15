# Opus review required

Status: awaiting independent Opus verification. Review `rtl/cordic16.v`, `rtl/cordic_stage.v`, `docs/design.md`, and the testbench. Re-run `./scripts/run_tests.sh` and `./tests/negative_gate.sh`. Verify phase encoding, all quadrant signs, atan constants, signed fixed-point arithmetic, saturation, and claimed latency/throughput. No synthesis or timing result is available; Icarus simulation only.
