# State machine and validation scope

The detector samples synthetic three-axis acceleration and angular rate at 50 Hz. A low acceleration magnitude lasting at least the configured free-fall interval enters `FREE_FALL`. An acceleration magnitude or absolute vector jerk crossing its threshold moves to `IMPACT`. A later state tracks orientation change from a one-second initial gravity reference and requires low angular rate plus a low sliding acceleration-magnitude variance for the configured hold time before entering `ALARM`.

Scenarios include a staged fall, near-fall with recovery motion and smaller posture change, walking, a sit-down impact without preceding free fall, and a dropped wearable. The dropped-device case intentionally resembles a fall to this simple classifier and is expected to false alarm. This is a disclosed failure mode, not a result to hide.

All scenario traces are synthetic and share simple handcrafted distributions. The emitted confusion counts, sensitivity, precision, and false-alarms/hour are descriptive only for this five-trace toy set. They are not clinical performance estimates. The FSM does not account for user variability, placement, mobility aids, falls without free-fall, device removal, sensor saturation, or alarm response.

## Opus review required

Review the feature units, sample interval, jerk calculation, baseline gravity vector, state transition ordering, immobility variance window, and the positive and negative scenario outcomes. Check the known device-drop false alarm and ensure synthetic scores are not reported as real-world performance.
