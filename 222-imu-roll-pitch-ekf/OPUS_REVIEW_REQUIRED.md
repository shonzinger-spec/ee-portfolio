# Review record

Status: **reviewed and corrected, 31 December 2026.** Reviewed by Claude, which also wrote the corrections. The corrections have not had a separate review.

## Findings

The original equations were correct away from vertical, and the smooth example reproduces: the error is still 0.074°. Problems corrected:

- **It stopped working near vertical.** Roll and pitch angles have no unique value there, and the filter refused every step past 89°. After a loop it stayed stuck. The filter now stores which way is up instead of two angles, so every attitude works.
- **A steady push was taken for a tilt.** A 0.3 g sideways push for 5 seconds gave a 19° error while the filter claimed about 0.1°. The filter now notices a lasting difference between measured and expected gravity and trusts the accelerometer less. The error is now about 1°.
- **It always started from level.** A device that started upside down was still 12° off after 5 seconds. The first believable reading now sets the starting tilt.
- **The gyro-only comparison was unfair,** because it started from the wrong angle. It now starts from the true one. Its error is 7.3°, so the filter's advantage remains.
- **Errors across ±180° were scored as almost a full turn.** The score now takes the short way round.
- Six of eleven planted faults passed the tests. The gate now catches twenty-two.

## Remaining limits

**A long enough push still looks like a tilt.** At 0.3 g for 30 seconds the error reaches about 20° and can take about 40 seconds to clear, while the filter claims less than 2°. Small pushes near 0.05 g give errors of 2 to 3°. During any push the claimed uncertainty is too low. The tuning was chosen on this simulation. Heading cannot be found from these sensors. No real sensor data, scale errors, misalignment, temperature drift or saturation is included.
