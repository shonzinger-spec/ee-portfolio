# Review record

Status: **reviewed and corrected, 2 January 2027.** Reviewed by Claude, which also wrote the corrections. The corrections have not had a separate review.

## Findings

The split into an outgoing and a returning wave was correct. What was calculated from it was not reliable. Problems corrected:

- **The verdict depended on a setting.** Reflection was measured in a sliding time window. With a window of 11 samples the standing wave ratio was infinite, with 51 it was about 2.6, and with 201 or more no limit was broken. All of these described the same signal.
- **It reported a violation before the signal arrived:** at 0.47 ns, while the wave reaches the load at 1 ns.
- **The first and last part of a record were wrong** by up to 30 %.
- **A reversed current was not noticed.** It gave reflections up to 329 times the signal.
- Tests caught five of ten planted faults. The gate now catches twenty-one.

Reflection depends on frequency, so it is now calculated for each frequency of the repeating signal, from its last full period. No window has to be chosen. For the example, the reflection coefficient agrees with theory to within 0.005 up to 10 GHz, and it returns the 2 pF that was put into the circuit.

## Remaining limits

The signal must repeat, and its period must be given. A single pulse cannot be analyzed. Values exist only at multiples of the repetition rate. Nothing was compared with a measured line.
