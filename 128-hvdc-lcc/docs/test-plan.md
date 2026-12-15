# Verification checklist

- Balanced three-phase input yields nominal positive sequence and zero negative sequence.
- Symmetric phase-angle skew decreases positive-sequence magnitude and produces negative sequence.
- Interleaved bridge schedule contains twelve events per cycle with 30° event spacing.
- The 20° case stays inside alpha limits and recovers target active power within 2% after the disturbance.
- The 30° case demonstrates declared operating-limit saturation and power collapse rather than a false recovery claim.
- CLI outputs parseable JSON, a time series CSV, and an XML-valid SVG plot.
- A firing-angle sign mutant that raises alpha when power is below target is rejected by the recovery test.

Passing checks describe only the configured average-value synthetic model.
