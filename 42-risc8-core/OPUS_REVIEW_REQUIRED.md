# Opus review required

Status: awaiting independent Opus verification. Review every RTL module, the instruction table, and `tb/tb_risc8.v`. Re-run `./scripts/run_tests.sh` and `./tests/negative_gate.sh`. Inspect forwarding priority, store-data hazards, load-use stalls, branch flushing, halt drain, register-zero behavior, and synthesizability. Simulation passing is not proof of timing closure or production correctness.
