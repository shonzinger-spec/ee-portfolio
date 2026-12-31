# Review record

Status: **reviewed and corrected, 30 December 2026.** Reviewed by Claude, which also wrote the corrections. The corrections have not had a separate review.

## Findings

The rotor-energy equation and the start sequence are correct. Problems corrected:

- **Engines often could not connect.** The synchronizer compared the generator's angle with the bus angle one step later, about 22 degrees apart. It therefore settled outside its own 10 degree limit, and the example worked only because it began at 4 and 6 degrees. Both angles are now taken at the same instant, and engines connect from any starting angle.
- **A failed bus kept running.** Frequency fell to 48 Hz, or 18 Hz when overloaded, with no protection. The bus now trips 3 Hz from nominal.
- **Invalid settings looked perfect.** A missing load value gave a steady 60 Hz. Every setting must now be finite and in range.
- **The flywheel was never recharged,** although the README said so. Spare engine power (0.4 MW) now recharges it.
- Frequency was restored by a damping term with no power behind it and with mismatched units. The flywheel now supplies that power, and damping is a small change in load.
- Flywheel power could rise faster than its stated limit, and the first shortage was understated: it is the full 2 MW.
- Eight of eleven planted faults passed the tests. The gate now catches eighteen.

The lowest frequency changed from 59.98 to 59.93 Hz.

## Remaining limits

The angle an engine reaches at rated speed is an input, not calculated. After connection the engines are treated as locked to the bus; power swings between machines, voltage, governors and fault protection are not modeled. The flywheel knows the load exactly. The second engine connects but carries no load unless the first is full.
