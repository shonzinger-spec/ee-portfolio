# Review record

Status: **reviewed and corrected, 2 January 2027.** Reviewed by Claude, which also wrote the corrections. The corrections have not had a separate review.

## Findings

The equations of the ringing circuit were correct. The recommended resistor was not. Problems corrected:

- **Voltage spikes were judged at the average current.** They are worst at the peak of the current wave. At the peak, the recommended 1.7 Ω broke the 840 V limit.
- **Switching loss was counted twice.** All twelve transistors were charged with a full loss in every period. In each half-bridge only one of the two has it.
- **Part of the turn-off was missing:** the time in which the voltage rises, with its loss and its speed. The reported speed was only that of the ringing afterwards.
- **The gate was not described fully.** Turn-off used the gate current of turn-on. The gate's off voltage, its threshold and its total charge are now separate values.
- The best resistor was the nearest point of the sweep, so it changed with the number of points. It is now calculated exactly.
- The charge in the output capacitances is now counted. It adds loss at turn-on and saves some at turn-off.
- Tests caught one of ten planted faults. The gate now catches twenty.

**The answer changes:** the smallest allowed resistor is 10.05 Ω instead of 1.71 Ω. The off voltage (−4 V), the threshold (3 V) and the total gate charge (190 nC) are new assumptions. The other example values are unchanged.

## Remaining limits

All values are invented. Output capacitance is constant here, but changes strongly with voltage in a real transistor. Recovery charge does not depend on speed. Temperature, ringing of the gate, shared source inductance and the spike on the opposite diode at turn-on are left out. A real design needs measured switching waveforms.
