# Verification plan

- Check exact per-axis pulse counts, direction signs, time ordering, and final integer endpoints.
- Verify that every step of 60 random paths is within half a step of the ideal line, and that no two steps of an axis exceed its speed limit.
- Compare step times with a separate calculation of the speed profile.
- Check path feed and per-axis speed caps, acceleration timing, multiple segments, reverse motion, and zero-length segments.
- Reject invalid axes, waypoints, feed, and workspace violations.
- Run seeded random integer line cases and check exact final counts plus strictly increasing event timestamps.
- Parse example CSV/JSON and verify PNG signature.
- Break twenty-one rules one at a time; a test must fail for each.

These checks validate the offline interpolation logic, not a machine controller, drive waveform, or CNC safety system.
