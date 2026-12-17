# Industrial overcurrent relay coordination study (simulated, open source)

**[Explore the simulation in Signal Lab ↗](https://shonzinger-spec.github.io/ee-portfolio/#21)**

[![Protection relay coordination · Primary and Backup · Current(A)](../docs/motion/21.gif)](https://shonzinger-spec.github.io/ee-portfolio/#21)

A radial factory-feeder example with a downstream primary relay and upstream backup relay. The tool converts primary fault current through each CT ratio, computes pickup multiples (PSM), evaluates inverse-time trip characteristics, searches discrete pickup and time-dial settings, and reports the coordination margin across near, mid-feeder, and remote fault cases. A baseline setting deliberately demonstrates miscoordination detection.

## Simulation output

![Coordination plot](docs/coordination_plot.png)

## Standards interpretation

The prompt points to IEEE C37.91 for inverse-time curves. IEEE describes C37.91 as its guide for protecting power transformers; inverse-time overcurrent characteristic equations are covered by IEEE C37.112. This example uses the static C37.112 curve form with commonly published moderately, very, and extremely inverse coefficients, while this scenario selects the very-inverse family. That scope correction and references are documented in [docs/standards_note.md](docs/standards_note.md). The implementation is a simplified static curve study, not a standards compliance tool.

## Run

```sh
python3 -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
make test
make negative
make run
```

The run writes `docs/coordination_matrix.csv` and `docs/coordination_plot.png`; `docs/run.log` and `docs/negative_gate.log` preserve command output. Settings and currents are illustrative study inputs, not field-calculated short-circuit values or approved relay settings. Do not use them to configure energized equipment.

Independent Opus review is pending; see [OPUS_REVIEW_REQUIRED.md](OPUS_REVIEW_REQUIRED.md).
