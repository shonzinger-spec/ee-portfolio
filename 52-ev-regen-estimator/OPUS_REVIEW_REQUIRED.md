# Review record

Status: **reviewed and corrected, 30 December 2026.** Reviewed by Claude, which also wrote the corrections. The corrections have not had a separate review.

## Findings

The force and energy equations and the EPA speed trace are correct. Problems corrected:

- **Friction brakes were never used.** The car recovered energy down to a standstill, so the two published lines were identical. Regeneration now fades out between 12 and 5 km/h.
- **The battery only charged.** It ended the drive fuller than it began. Driving energy and a 0.4 kW accessory load now drain it, and the summary reports consumption and the share saved by regeneration.
- **Motor torque was misreported when the battery limited charging:** 260 Nm where 19 to 35 Nm was used, with the efficiency of the larger torque. The torque that fits the limit is now found and reported.
- The documented motor power limit did not exist. It is now 150 kW, and a 3% driveline loss is included.
- The planted-fault gate never ran the project's tests. It does now.
- Missing settings were accepted.
- Ten of eleven planted faults passed the tests. The gate now catches nineteen.

Recovery changed from 74.3% to 69.3% of braking energy.

## Remaining limits

The vehicle, efficiency map and fade speeds are illustrative. Driving uses one fixed efficiency. The car is assumed to follow the trace exactly, with all regeneration available whatever the tire grip, gradient or battery temperature.
