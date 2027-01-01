# Review record

Status: **reviewed and corrected, 1 January 2027.** Reviewed by Claude, which also wrote the corrections. The corrections have not had a separate review.

## Findings

The two-part matches, their part values and the chart's coordinates are correct. Problems corrected:

- **Microstrip impedance was too low,** by 9% in the example (45.5 Ω instead of 50.3 Ω) and up to 21% elsewhere. The formula used the board material's own constant instead of the lower effective one, because part of the field is in air. Hammerstad and Jensen's formulas are now used. They agree with a separate numerical field solution within 0.6% in every case tested.
- **A match with a single part was never offered,** even when one part is enough. It is now listed first.
- **The chart drew straight lines** between points. Each part moves the impedance along an arc, which is now drawn.
- **The frequency sweep did not exist,** although the README described it. Reflection is now calculated from 4.64 to 6.96 GHz, with the range below 0.1 and the worst value when the parts are 5% off. The site shows the sweep.
- The program said that some loads cannot be matched. Every load with resistance can be.
- All nine planted faults passed the tests. The gate now catches nineteen.

## Remaining limits

Parts and wiring are ideal. At 5.8 GHz real parts of this size have losses and unwanted inductance or capacitance that matter. Away from the design frequency, the load is assumed to behave as a resistor in series with one inductor or capacitor. Copper thickness, frequency effects in the board, connectors and losses are left out. The match is to a real resistance, not to a complex source.
