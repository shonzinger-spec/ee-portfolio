# Review record

Status: **reviewed and corrected, 2 January 2027.** Reviewed by Claude, which also wrote the corrections. The corrections have not had a separate review.

## Findings

The impedance calculation was correct. Problems corrected:

- **Most peaks were overlooked.** A peak was compared only with the next frequency step, so only extremely sharp ones counted. The example has four, and one was reported. With finer steps none was. A peak at 65 MHz above the target was missed. Peaks are now measured against the valleys beside them, and do not depend on the step.
- **There was no voltage regulator.** The highest impedance was therefore found at the lowest frequency. A regulator can now be added, and the example has one. It adds a fifth peak, at 0.27 MHz.
- **Only the built-in example could be run.** Boards are now described in a JSON file.
- **Two parts with the same name overwrote each other** in the results. This is now refused.
- The share of frequency steps above the target said little. The exact ranges are now listed, with the worst value in each.
- Each peak now names the two parts that cause it.
- Five of ten planted faults passed the tests. The gate now catches twenty.

A duplicate set of outputs was removed.

## Remaining limits

The board and its parts are invented. The model has no geometry: above some 100 MHz, where wavelengths approach the board's size, real boards behave differently. Ceramic capacitors lose capacitance under voltage, and this must be entered by hand. The regulator is a resistor and an inductor; its control loop is not modeled. Results have not been compared with a measurement.
