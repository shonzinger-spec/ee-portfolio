# Opus review required — Prompt 126

**Status: awaiting independent review. Do not describe this as protection-grade or suitable for real settings.**

Please inspect the implementation and evidence independently before this project is accepted. Check:

1. Whether the one-cycle Fourier estimator returns correctly referenced RMS phasors and handles incomplete windows safely.
2. Whether the mho geometry, nested-zone selection, timer behavior, and sample-index timing are correct.
3. Whether the synthetic waveform assumptions and all excluded protection functions are clearly explained.
4. Whether tests genuinely reject incorrect zone geometry/timing, and whether the isolated comparator-bypass negative gate is meaningful.
5. Whether the CLI output agrees with the tested model and is reproducible.

## Evidence to review

- `docs/verification.log`
- `output/summary.json`
- `output/relay_trace.csv`
- `output/rx_plot.svg`
- `tests/test_relay.py`
- `tests/negative_gate.sh`

The project models only balanced phase-A apparent impedance with ideal sinusoidal sources. It is not a relay algorithm validation or real-world protection recommendation. No Opus approval has been recorded yet.
