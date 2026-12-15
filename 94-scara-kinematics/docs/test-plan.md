# Verification plan

- Round-trip representative joint states through forward and both inverse branches.
- Verify the homogeneous transform frame, endpoint coordinates, yaw, and vertical offset.
- Detect outer-workspace singularity and reject targets in the inner unreachable hole, outside reach, or outside joint limits.
- Sample a multi-waypoint Cartesian path and independently reconstruct each point with forward kinematics.
- Check malformed path data rejection and CSV/JSON/PNG output integrity.
- Run an isolated inverse-equation sign mutant and confirm the round-trip tests detect it.

Passing these checks verifies consistency of the kinematic equations in the specified simulated model only.
