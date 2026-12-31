# Review record

Status: **reviewed and corrected, 31 December 2026.** Reviewed by Claude, which also wrote the corrections. The corrections have not had a separate review.

## Findings

The averaged power stage and the rule for the smallest added ramp are correct. Problems corrected:

- **The current was never fed back.** The model computed a current-mode gain but left out the current itself, so it described voltage control with a resonance. The current loop is now closed, including its once-per-cycle sampling.
- **The stability figure was wrong.** The old loop crossed unity gain three times, and the program reported the margin at the first one, 151°. The margin at the last was 36°. It now reports the worst crossing.
- **Nothing independent checked the model.** A second simulation now switches the converter cycle by cycle. The two agree on the loop, on the load step, and on the gain at which control is lost.
- **There was no load step,** although the README described one. The figure and the site now show the output after a 1 A load increase.
- **The added ramp was too small.** It is now 3 times the minimum instead of 1.5, so that a current error dies out quickly.
- The duty could be set to a value that did not match the voltages. It is now calculated, including the inductor's resistance.
- Missing settings were accepted.
- Five of ten planted faults passed the tests. The gate now catches nineteen.

The controller settings had to be chosen again, because the old ones suited the wrong model.

## Remaining limits

The controller is an ideal circuit without delay or output limits. There is no current limit, start-up, switching loss, dead time or component tolerance. The averaged model gives a dip of 127 mV and the switching simulation 121 mV. The model is for one operating point; a different load or input voltage changes the margins. It says nothing about light load, where the current could reverse. No hardware was measured.
