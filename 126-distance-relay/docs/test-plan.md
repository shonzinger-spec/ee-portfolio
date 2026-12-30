# Verification checklist

- Recover a known RMS sinusoidal phasor after the initial incomplete one-cycle window.
- Check mho circle origin, reach boundary, and out-of-reach point.
- Route synthetic impedance points to zones 1, 2, and 3 and reject a point outside all zones.
- A close-in synthetic fault trips in zone 1 within one cycle at each of 80 fault instants.
- Faults from 0.81 to 1.4 line lengths never trip zone 1, at each of 80 fault instants.
- Faults that move between zones, clear, or sit on a boundary with noise use the correct timer.
- Harmonic distortion does not block a trip, and current below 50 A does not cause one.
- A remote line synthetic fault misses zone 1 and trips in zone 2 only after its 0.3 s timer.
- A backup fault trips in zone 3 after its 0.8 s timer; balanced load remains stable.
- Reject incompatible sampling and out-of-order reach configuration.
- Execute the CLI to produce parseable summary JSON, a CSV trace, and SVG visualization.
- Break fifteen rules one at a time in a disposable copy and confirm that a test fails each time.

These checks establish behavior of this toy model only. They do not validate an actual relay, settings, breaker clearing time, or real network case.
