# Review record

Status: **reviewed and corrected, 2 January 2027.** Reviewed by Claude, which also wrote the corrections. The corrections have not had a separate review.

## Findings

The link between currents and magnetic flux was correct. Problems corrected:

- **The simulation broke down after about 1.2 seconds.** The simple step-by-step method made a small swing of the magnetic flux grow without end. The example stopped at 1 second and hid this. A more accurate method keeps it steady, also over 40 seconds.
- **The example was already off.** It delivered 13 kvar of reactive power instead of 50.
- **The machine was not realistic.** Its inductances were almost fifty times too large for a 2 MW generator, and the grid voltage was too low by a factor of 1.41. The values are now typical for this size.
- **The rotor's power was missing.** In this type of generator, part of the power flows through the rotor converter. Below synchronous speed the rotor takes power from the grid, above it the rotor delivers power. Both parts are now counted.
- **The turbine never looked for its best speed.** The requested power now lets the rotor settle near it.
- One control setting had no effect.
- Tests caught three of ten planted faults. The gate now catches twenty-one.

The example is new: a gust, a step in reactive power, and an order from the grid operator to reduce power.

## Remaining limits

The machine values are typical but belong to no real generator. The converters are ideal and lossless. Blade angle control is replaced by a fixed upper limit. The controller knows the machine values exactly and measures without noise. Grid faults are not covered.
