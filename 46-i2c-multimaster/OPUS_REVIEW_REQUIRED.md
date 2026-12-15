# Opus review required

Status: awaiting independent Opus verification. Review `rtl/i2c_master_tx.v`, the two-bus testbench, and `docs/design.md`. Re-run `./scripts/run_tests.sh` and `./tests/negative_gate.sh`. Independently inspect open-drain bus behavior, SCL waiting, simultaneous-start arbitration, loser release without STOP, ACK/NACK sampling, and monitor pulses. This is a byte-transmit teaching block, not a complete standards-verified I²C peripheral.
