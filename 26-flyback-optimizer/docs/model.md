# Model, assumptions, and data contract

## Inputs

`cores.csv` contains core identifiers, effective area `Ae`, winding window `Aw`, mean turn length `MLT`, magnetic path length `le`, permitted gap, and a wire-table path. `materials.csv` contains material `Bsat` and Steinmetz coefficients `k`, `alpha`, and `beta`, plus density and thermal conductivity. All dimensions in the CSV headers are explicit. Transcribed values should retain source, datasheet revision, test frequency, flux convention, and temperature in an accompanying provenance note. Bundled rows are fictional examples and must never be cited as vendor data.

The design JSON specifies switching frequency, target primary inductance, peak current, input voltage, duty cycle, output power, flux limit, temperature, fill limit, and search bound. Presently voltage and duty are retained in the input for context; this screening model uses the supplied inductance and peak current directly and does not solve a converter operating point. It only considers round copper wires listed in the wire table.

## Equations

Peak flux in a gap-dominated inductor is estimated as `Bpk = Lp * Ipk / (N * Ae)`. The saturation constraint uses the lower of the user limit and material `Bsat`. Gap is estimated from `L = N² * mu0 * Ae / g`, assuming the gap dominates reluctance. Winding fill is `N * Awire / Aw`; candidate rejection also limits the layer count.

Copper resistance uses the wire's bare circular area and temperature-adjusted bulk copper resistivity. Skin depth is `sqrt(rho / (pi * f * mu0))`. AC resistance uses a conservative heuristic multiplier that increases with wire diameter / skin depth and with squared layer count; it is not a Dowell solution and does not calculate detailed proximity fields. RMS current is approximated as `Ipk / sqrt(3)`. Core loss is the generalized Steinmetz estimate `Pv = k * f^alpha * Bpk^beta`; total core loss is `Pv * Ae * le`. Candidate efficiency is `Pout / (Pout + Pcore + Pcopper)`. The temperature screen combines a characteristic core conduction path with an assumed 30 W/m²K surface convection coefficient and a 25 C ambient; candidates above the requested maximum temperature are rejected. This thermal estimate is only a screening approximation and is not validated against a finished part.

## Limits

This is a deterministic candidate-ranking tool, not a magnetic FEA solver. It does not solve Jiles-Atherton hysteresis loops, fringing-field loss, winding proximity fields, interleaving, leakage inductance, secondary winding design, insulation, bobbin margins, parasitic capacitance, core-loss waveform correction, or detailed thermal gradients. Steinmetz coefficients are only meaningful in the units and waveform/frequency/temperature range used to fit the source data. Manufacturer datasheets may provide loss curves rather than coefficients; fitting those curves is an explicit future input-preparation step, and raw PDF ingestion is not implemented. No optimized candidate should be built without checking the selected core and wire against primary datasheets and validating the converter experimentally.

## Opus review required

Independently verify the dimensional equations, flux convention for flyback operation, Steinmetz units, fill-factor interpretation, wire-layer handling, skin/proximity approximation, and thermal ranking. Challenge the candidate feasibility filters and confirm the negative gate catches a removed saturation check. Assess whether the README and result fields prevent illustrative data from being mistaken for a production recommendation.
