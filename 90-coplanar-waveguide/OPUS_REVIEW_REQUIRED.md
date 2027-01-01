# Review record

Status: **reviewed and corrected, 1 January 2027.** Reviewed by Claude, which also wrote the corrections. The corrections have not had a separate review.

## Findings

The elliptic integrals, the impedance formula and its copper-thickness term are correct. A separate field calculation agrees within 3% for ordinary shapes. Problems corrected:

- **The formula drifted without warning when the gaps were wide.** It reads 5% high at a 1 mm gap and 9% high at 2 mm, on this 0.5 mm board. The program now solves the electric field numerically for every shape, shows both results, and warns when they differ by more than 4%.
- **For the example, the formula gives 50.0 Ω and the field solution 49.2 Ω.** The summary now also gives the trace width and gap that reach the target in the field solution.
- **Manufacturing variation was not shown.** With the trace 25 µm too wide or narrow, permittivity 0.2 off and the board 10% thicker or thinner, the example lies between 45 and 55 Ω.
- **A target that cannot be reached crashed the program.** It now says what the board can reach, and still gives the other answers.
- Five of ten planted faults passed the tests. The gate now catches twenty.

## Remaining limits

The field solution is two-dimensional and ignores frequency and losses. It is about 0.5% low in a case with an exact answer. The copper is rectangular, and solder mask is left out, although it lowers the impedance. The ground areas are assumed to be well connected by vias. No board was made or measured.
