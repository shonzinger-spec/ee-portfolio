# Review record

Status: **reviewed and corrected, 1 January 2027.** Reviewed by Claude, which also wrote the corrections. The corrections have not had a separate review.

## Findings

The amplifier polynomial and the fitting method are correct. The way they were used and measured was not. Problems corrected:

- **The improvement was unreliable.** The published example improved by 17 dB. Of 200 other random signals, 27 came out worse than with no correction, and the typical gain was 6 dB. On 25 signals the corrected version now gains 26.5 dB on average (median), and never less than 20 dB.
- **Repeated rounds were fitted to the wrong signal.** From the second round on, the program compared the amplifier's output with the original signal, not with the corrected signal it had sent. That undid the correction. All rounds now work, although the first does most of the work.
- **The measurement hid leakage.** It skipped the joins between blocks of data. A spectrum analyzer would have shown about −20 dB before and after, because the test signal itself leaked that much. The signal is now filtered, as in a real transmitter, and the whole of it is measured.
- **The amplifier could deliver unlimited power.** It now stops at an input of 1.0, and the correction never asks for more. The signal level is lower, so that its peaks fit.
- **Limits were not shown.** `robustness.csv` now shows other signal levels, a noisy measuring receiver, a different kind of amplifier, and an amplifier that changed after fitting.
- Missing samples were accepted. If no correction helps, none is applied, and the program says so.
- Seven of ten planted faults passed the tests. The gate now catches twenty-two.

## Remaining limits

The amplifier is invented. Its distortion has the same form as the correction, which favors the method, although a second amplifier with a different formula gives a similar result. Heating, bias drift over time, converters and the radio stage are not modeled. Correction does not create power: at a drive of 0.40 the peaks do not fit, and only 5 dB is gained.
