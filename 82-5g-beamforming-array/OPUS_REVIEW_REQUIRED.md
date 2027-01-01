# Review record

Status: **reviewed and corrected, 1 January 2027.** Reviewed by Claude, which also wrote the corrections. The corrections have not had a separate review.

## Findings

The phase rule, rounding to the phase settings, and the pattern itself are correct, and the published pattern is unchanged. Problems corrected:

- **A second beam as strong as the wanted one was not mentioned.** It appears when the elements are too far apart: at 0.6 wavelengths, steering to 45° also sends full power to −74°. The summary and the command line now warn, and give the angle.
- **With one-bit phase control the program reported a beam at −45° instead of +45°.** Both exist and are equal. It now follows the wanted one and warns about the other.
- **Power lost to coarse phase settings was hidden,** because every pattern was scaled to its own peak. The loss is now reported: 19% at two bits.
- **The element count could not be changed from the command line,** although the README asks the reader to do it. There is now an `--elements` option.
- **The 3D picture could miss the beam.** It took one sample every 5°, and the beam is 2.2° wide. It now follows the beam.
- Beam width was limited to steps of the plotted angle. It is now exact, and not given when the beam runs past the end of the array.
- Fractional element counts and very coarse sweeps caused crashes or nonsense.
- Eight of ten planted faults passed the tests. The gate now catches twenty.

## Remaining limits

The elements are ideal: they radiate equally in all directions, do not affect each other and have equal strength. The phases are right for one frequency only. At other frequencies the beam moves (beam squint), which is not calculated. Nothing was compared with a real antenna.
