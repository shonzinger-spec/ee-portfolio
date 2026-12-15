# AC traction substation profile (Prompt 164)

This simulated, open source utility estimates quasi-static pantograph voltage and upstream phase unbalance for a 25 kV, 50 Hz corridor. Three substations connect single-phase traction transformers across AB, BC, and CA pairs on an equivalent three-phase 110 kV source. Moving freight trains draw traction, coast, and regenerate along a 30 km catenary.

## Run

```sh
python3 -m pip install -r requirements.txt
python3 -m pytest -q
python3 -m traction --config examples/demo.json --out output/demo
tests/negative_gate.sh
```

## Limits

The model is a fundamental-frequency phasor calculation. It uses lumped equivalent impedances, nearest-substation feeding, constant-PF constant-power train loads, and a simple negative-sequence VUF. It omits autotransformer-fed 2×25 kV details, transformer vector groups beyond phase-pair assignment, harmonics, distributed line capacitance, faults, protection, substation controls, and real train trajectories. Values are illustrative and not planning or design approval results. See [`docs/model.md`](docs/model.md).
