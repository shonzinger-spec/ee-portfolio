# Verification plan

- Verify endpoint position, velocity, and acceleration, seven-segment jerk order, and velocity/acceleration/jerk limits over dense samples.
- Exercise short triangular profiles, acceleration-limited profiles, long cruise profiles, negative-direction motion, and a stationary joint synchronized with a moving joint.
- Verify time-stretch scaling preserves kinematic limits and common end time.
- Reject invalid inputs and out-of-range sample times.
- Check generated CSV row count, JSON summary residual, and PNG signature.
- Isolate a mutant that reverses the final jerk segment; endpoint/reference tests must catch it.

Passing these checks verifies the implementation against its rest-to-rest model; it is not a hardware performance or safety qualification.
