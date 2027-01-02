# Verification plan

- Verify endpoint position, velocity, and acceleration, seven-segment jerk order, and velocity/acceleration/jerk limits over dense samples.
- Exercise short triangular profiles, acceleration-limited profiles, long cruise profiles, negative-direction motion, and a stationary joint synchronized with a moving joint.
- Verify time-stretch scaling preserves kinematic limits and common end time.
- Reject invalid inputs and out-of-range sample times.
- Check generated CSV row count, JSON summary residual, and PNG signature.
- Compare 200 random moves with the exact shortest time.
- Check that joints stay in proportion within every limit, and that exported rows are equally spaced.
- Break twenty-two rules one at a time; a test must fail for each.

Passing these checks verifies the implementation against its rest-to-rest model; it is not a hardware performance or safety qualification.
