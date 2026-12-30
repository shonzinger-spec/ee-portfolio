# Review record

Status: **reviewed and corrected, 30 December 2026.** Reviewed by Claude, which also wrote the corrections. The corrections have not had a separate review.

## Findings

The section method, factor application, charge counting and voltage calculation are correct. Problems corrected:

- **It could recommend a battery that failed its own voltage check.** With a 200 A surge in the last minute it chose 300 Ah, the bus fell to 102 V against a 105 V limit, and the command still reported success. Selection now requires both checks, and no solution is an error.
- **A larger battery barely helped the voltage**, because resistance did not depend on size. It now scales.
- **Short surges were nearly free.** Peukert's law was used down to one minute, where it allows 21 A per ampere-hour. The rate is now capped at 1.2, an illustrative value. The surge case above now needs 494 Ah.
- Aging, temperature and margin factors below one were accepted and reduced the requirement. A partly charged battery was not allowed for.
- An empty battery could pass, because voltage at zero charge equals the limit.
- Eight of nine planted faults passed the tests. The gate now catches sixteen.

The default example is unchanged: 208.6 Ah required, 250 Ah selected, 115.55 V minimum.

## Remaining limits

The rate curve, rate cap, resistances and voltage curve are illustrative and must be replaced by manufacturer data. There is no random load, cell variation or charger. No IEEE 485, Class 1E or plant-design claim is made.
