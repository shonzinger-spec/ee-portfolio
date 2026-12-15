# Verification plan

- Check exact per-axis pulse counts, direction signs, time ordering, and final integer endpoints.
- Verify DDA line deviation is bounded by one step for the tested line.
- Check path feed and per-axis speed caps, acceleration timing, multiple segments, reverse motion, and zero-length segments.
- Reject invalid axes, waypoints, feed, and workspace violations.
- Run seeded random integer line cases and check exact final counts plus strictly increasing event timestamps.
- Parse example CSV/JSON and verify PNG signature.
- Mutate negative-axis direction in an isolated copy; endpoint and direction tests must fail.

These checks validate the offline interpolation logic, not a machine controller, drive waveform, or CNC safety system.
