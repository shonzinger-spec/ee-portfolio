# Review record

Status: **reviewed and corrected, 2 January 2027.** Reviewed by Claude, which also wrote the corrections. The corrections have not had a separate review.

## Findings

The stability check and the margins were calculated correctly. Problems corrected:

- **A much better controller was missed.** The search could not place the controller's filter below the first resonance. The result sat at the edge of the allowed range, and nothing said so. The new design settles in 1.1 s instead of 5.5 s, and its gain margin is 14 dB instead of 7.
- **The notes said that a faster target was impossible for this controller.** That was only true within the old search range. At a target of 8 rad/s the new search just misses two requirements, and reports which.
- **Narrow resonance peaks fell between the frequency steps.** The old design's worst sensitivity peak was 1.84, not 1.74. The steps are now much finer around each resonance.
- **One performance weight was only right for a target of 1 rad/s.** It now scales with the target, and a weighted result below one means that all limits are kept.
- Only some combinations of extreme plants were tried. All 32 are now included, and the finished design is also tried on 500 random plants.
- Eight of ten planted faults passed the tests. The gate now catches twenty-one.

## Remaining limits

The plant is invented. Plants and frequencies are sampled, so this is strong evidence but no proof. The controller has a fixed simple form; a notch filter or a full synthesis could do better. Limits of the motor, delays and sensor noise are not modeled.
