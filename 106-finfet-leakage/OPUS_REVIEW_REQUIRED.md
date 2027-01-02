# Review record

Status: **reviewed and corrected, 2 January 2027.** Reviewed by Claude, which also wrote the corrections. The corrections have not had a separate review.

## Findings

The tunneling integral was correct, but the results built on it were not usable. The model has been rewritten. Problems corrected:

- **A longer channel leaked more.** In reality a shorter channel leaks far more. The barrier height did not depend on the channel length at all. Source and drain now pull the barrier down from both ends, by an amount that depends on the length, the fin and the insulation.
- **Gate current was over 99% of the total at every point,** so the comparison of leakage paths said nothing. It now flows only at the edge of the drain and is scaled from one stated reference value.
- **Currents used invented multipliers.** The current over and through the barrier now follows from one standard formula (Landauer), without a free multiplier.
- **A switched-on transistor was accepted** and gave 14 A per micrometer. The model is for a transistor that is off, and now refuses anything else.
- Missing settings were accepted.
- Nine of ten planted faults passed the tests. The gate now catches twenty.

## Remaining limits

The device is invented and has not been compared with a detailed device simulator or a measurement. The barrier formula is a simplified one and is least reliable at 5 and 6 nm. The tunneling formula is approximate, and exact solutions can differ severalfold. The gate current is only as good as its reference value. Quantum confinement in the fin, scattering, defects, band-to-band leakage at the drain and variation between devices are left out.
