# Review record

Status: **reviewed and corrected, 1 January 2027.** Reviewed by Claude, which also wrote the corrections. The corrections have not had a separate review.

## Findings

The radar signal, the two-step FFT, and the distance and speed scales are correct. They match a separate numpy calculation. Problems corrected:

- **With nothing in front of it, the radar reported 16 objects.** Anything within 18 dB of the strongest signal counted, so noise alone produced a list. The threshold now comes from the measured noise, and allows one false alarm in about 1,000 maps.
- **Weak objects were missed beside strong ones,** for the same reason. An echo 40 dB weaker than another is now found. What a strong echo spills into other cells is calculated, so that it does not count as an object.
- **Objects closing faster than 24.3 m/s were refused.** A real radar shows them at a wrong speed: 30 m/s appears as −18.7 m/s. The program now shows that, and warns.
- **Distances came in steps of 0.3 m.** Position between cells is now calculated.
- The summary now says for each target whether it was found.
- Missing settings and fractional sweep counts caused crashes.
- Six of ten planted faults passed the tests. The gate now catches twenty.

## Remaining limits

Two objects closer than about 0.75 m at the same speed merge, or appear at wrong distances. The noise is equal everywhere, and there are no reflections from the road. Echo strength is an input; real echoes fall with the fourth power of distance, 31 dB between 10 m and 60 m for the same object. A sweep treats the object as standing still. In a check with exact delays, motion moved the distance by up to about 0.3 m at 24 m/s, so the centimeter accuracy shown here is not what a real radar achieves.
