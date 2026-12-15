# Verification checklist

- Recover a known RMS sinusoidal phasor after the initial incomplete one-cycle window.
- Check mho circle origin, reach boundary, and out-of-reach point.
- Route synthetic impedance points to zones 1, 2, and 3 and reject a point outside all zones.
- A close-in synthetic fault trips in zone 1 after phasor-window latency only.
- A remote line synthetic fault misses zone 1 and trips in zone 2 only after its 0.3 s timer.
- A backup fault trips in zone 3 after its 0.8 s timer; balanced load remains stable.
- Reject incompatible sampling and out-of-order reach configuration.
- Execute the CLI to produce parseable summary JSON, a CSV trace, and SVG visualization.
- Flip the mho comparator in a disposable copy and confirm the zone-selection test fails.

These checks establish behavior of this toy model only. They do not validate an actual relay, settings, breaker clearing time, or real network case.
