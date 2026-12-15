# Opus review required

Status: awaiting independent Opus verification. Review `rtl/traffic_light_fsm.v`, `tb/tb_traffic_light_fsm.v`, and `docs/design.md`. Re-run `./scripts/run_tests.sh` and `./tests/negative_gate.sh`. Inspect every emergency transition and assert that conflicting greens remain impossible. This is educational RTL only; simulation does not establish field safety or validated signal timing.
