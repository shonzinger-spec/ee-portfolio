# Review record

Status: **reviewed and corrected, 1 January 2027.** Reviewed by Claude, which also wrote the corrections. The corrections have not had a separate review.

## Findings

The orbit period, the time in shadow, solar power and the battery efficiency rules are correct. Problems corrected:

- **The example satellite was running out of power, and the run stopped just before it did.** Each orbit took about 17 Wh more from the battery than it put back. The three-day run reported no lost power; with the same settings, the battery first ran out after 76 hours. The run now lasts seven days, prints the shortfall, and gives the array area that breaks even.
- **The lowest charge of each orbit was promised but never written.** It is now in `orbits.csv`.
- **The orbit plane and the Sun stood still.** Earth's bulge turns this orbit by about 4.6° a day, which changes the time in shadow. With that included, the battery first runs out after 101.5 hours and later recovers.
- The battery accepted and delivered any power, although limits were mentioned. Both now have a limit.
- The run took one step too many, and results changed slightly with the time step. Steps are now split where sunlight or load changes, so the step no longer matters.
- Missing settings and negative loads were accepted.
- Nine of ten planted faults passed the tests. The gate now catches twenty-four.

## Remaining limits

The orbit is a circle and the shadow is a cylinder with a sharp edge. The Sun's height above the equator stays fixed during a run, so runs of more than a few weeks are not realistic. The panels keep one angle to the Sun. The battery does not age or depend on temperature. All power figures are invented.
