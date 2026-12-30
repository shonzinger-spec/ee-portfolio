# State machine and validation scope

The detector samples synthetic three-axis acceleration and angular rate at 50 Hz.

| State | Moves on when | Returns to monitoring when |
|---|---|---|
| `MONITOR` | acceleration stays below 0.6 g for 0.08 s | |
| `FREE_FALL` | acceleration reaches 2.5 g, or jerk reaches 60 g/s | no impact within 1 s of the start of the low-g interval |
| `IMPACT` | next sample | |
| `POST_IMPACT` | the wearer is still for 90% of 1.5 s, at least 45° from the earlier posture | upright (within 30°) for 3 s, or 20 s after the impact |
| `ALARM` | latched | |

"Still" means low angular rate and low variation of acceleration over 0.4 s. The earlier posture is the average acceleration over the second that ends 0.2 s before the fall, so it does not depend on how the device was lying when it was switched on. Jerk is measured over at least 20 ms so that the threshold means the same at higher sample rates.

A missing reading (NaN) is skipped and never counts as stillness. Half a second without readings is reported as a sensor fault. An impact can last one sample at 50 Hz; if that sample is lost, the fall is missed.

Scenarios include a staged fall, near-fall with recovery motion and smaller posture change, walking, a sit-down impact without preceding free fall, and a dropped wearable. The dropped-device case intentionally resembles a fall to this simple classifier and is expected to false alarm. This is a disclosed failure mode, not a result to hide.

All scenario traces are synthetic and share simple handcrafted distributions. The emitted confusion counts, sensitivity, precision, and false-alarms/hour are descriptive only for this five-trace toy set. They are not clinical performance estimates. Someone who lies down within 20 s of a near fall will still cause a false alarm, and someone who keeps moving on the floor for 20 s will not cause one. The FSM does not account for user variability, placement, mobility aids, falls without free-fall, device removal, sensor saturation, or alarm response.
