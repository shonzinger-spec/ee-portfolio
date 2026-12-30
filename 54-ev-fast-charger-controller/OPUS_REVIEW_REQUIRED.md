# Review record

Status: **reviewed and corrected, 30 December 2026.** Reviewed by Claude, which also wrote the corrections. The corrections have not had a separate review.

## Findings

The inclusive thermal steps, checksum, sequence check, cell-voltage limit and charge counting are correct. Problems corrected:

- **A failed temperature sensor removed the thermal protection.** A NaN reading passed the frame check and counted as cool; a test pack reached 107 °C while charging. Every reading must now be plausible.
- **It charged at full current at any low temperature**, including −30 °C. It now stops below 0 °C and limits current below 10 °C.
- Current switched up and down around a thermal step: 913 mode changes in an hour in one case. The steps now have hysteresis.
- Falling current ignored the loop response and slew limit, dropping 58.5 A in one step. Only a stop is immediate now.
- At a low station voltage limit the output switched on and off 865 times and overshot by 3.6 V. It now eases off.
- Station power could exceed its limit by 0.04%, and polarization heating was described but left out.
- The gate never ran the tests, and five of eleven planted faults passed them. It now catches twenty-two.

## Remaining limits

Values that are wrong but plausible, such as a sensor stuck at 25 °C, are not detected. Cold limits are illustrative and there is no pack heater. No charging standard, contactor or isolation behavior is modeled. No battery-safety claim is made.
