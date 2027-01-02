# Review record

Status: **reviewed and corrected, 2 January 2027.** Reviewed by Claude, which also wrote the corrections. The corrections have not had a separate review.

## Findings

The separation of a wave into harmonics and the table of limits were consistent with their sources as far as these are public. The example did not answer its own question. Problems corrected:

- **Largest current and largest voltage were at the same harmonic,** although the text says they can differ. The circuit had nothing that could make them differ much. It now has a power-factor capacitor, as many plants do. Capacitor and supply swing together near the 11th harmonic.
- **The supply had two strengths.** The short-circuit power gave 24 kA and the impedance 33 kA. Changing the first never changed the voltage. Now one number sets both.
- **Timing differences between racks had no effect** on the result. A shift in time now turns each harmonic by its order, so high orders partly cancel.
- **The racks were unlike modern ones.** They drew 62 % third harmonic, as supplies without power-factor correction did. The example now uses a few percent.
- The voltage inside the building dropped far too much. Cable and transformer values are now plausible.
- The test for the harmonic separation checked a function that the program did not use.
- There was no way to enter other values.
- Tests caught none of ten planted faults. The gate now catches twenty-one.

## Remaining limits

Rack currents, network and capacitor are invented. The limits follow public descriptions of IEEE 519-2022 and were not compared with the licensed text. Only one moment is examined, while the standard asks for statistics over days. Racks draw the same harmonic current whatever the voltage does; real ones would react. The neutral conductor has no resistance.
