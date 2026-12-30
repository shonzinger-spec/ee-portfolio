# Industrial overcurrent relay coordination study (simulated, open source)

## In plain words

**Will the nearest relay clear a branch fault before the backup disconnects the whole feeder?**

1. The study converts the same fault current into the current each relay sees through its own measuring transformer.
2. It compares each reading with the relay pickup setting and uses a timing curve to calculate the delay before a trip.
3. Subtract the primary delay from the backup delay. A small or negative margin flags a setting where a local fault could cause a wider outage.

**[Explore the simulation in Signal Lab ↗](https://shonzinger-spec.github.io/ee-portfolio/#21)** · [View the source data](docs/coordination_matrix.csv)

[![Protection relay coordination · Primary and Backup · Current(A)](../docs/motion/21.gif)](https://shonzinger-spec.github.io/ee-portfolio/#21)

**Reading the results**

At 6,000 A the example gives about 0.32 s for the primary and 0.62 s for the backup. Their difference is the available time margin. Compare the other two simulated currents to see how that separation changes. The margin shrinks as current rises. These settings keep the required 0.30 s up to about 6,130 A; at 10,000 A only 0.25 s would remain, so they suit a feeder whose largest fault is 6,000 A.

## Implementation

A radial factory-feeder example with a downstream primary relay and upstream backup relay. The tool converts primary fault current through each CT ratio, computes pickup multiples (PSM), evaluates inverse-time trip characteristics, searches discrete pickup and time-dial settings, requires both relays to see at least 1.5 times pickup at every fault, and reports the coordination margin across near, mid-feeder, and remote fault cases. A baseline setting deliberately demonstrates miscoordination detection.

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

See [the review record](OPUS_REVIEW_REQUIRED.md) for what was checked.
