# Model, assumptions, and data contract

## Inputs

`cores.csv` holds the effective area `Ae`, winding window area and width, mean turn length, magnetic path length, largest gap, turn and layer limits, thermal resistance, and a wire table (its path is relative to `cores.csv`). `materials.csv` holds `Bsat`, relative permeability, Steinmetz coefficients (W/m³, Hz, T) and density. The wire table holds bare and insulated diameters. Bundled rows are fictional and must never be cited as vendor data. For real values, record the source, revision, test frequency, flux convention and temperature.

The design JSON gives the switching frequency, primary inductance, current limit, lowest input voltage, duty at full power, output power, flux and temperature limits, ambient temperature, and copper fill limit.

## Operating point

The turns ratio is assumed to be chosen for the stated duty `D`. Input power is output power plus the winding and core losses, found by repetition.

- Ripple: `dI = Vin D / (L f)`. Mean current during the on-time: `Pin / (Vin D)`.
- If that mean is at least `dI / 2`, the current never reaches zero and the peak is the mean plus `dI / 2`.
- Otherwise each pulse stores the energy it delivers: `L Ipk² f / 2 = Pin`, and the on-time shortens.

The peak must stay below the current limit.

## Equations

- **Saturation:** `L Ilimit / (N Ae)` must stay below both flux limits. The current limit is used because an overload reaches it.
- **Core loss:** `k f^alpha B^beta` times core volume, where `B = L dI / (2 N Ae)` is half the flux swing.
- **Air gap:** from the reluctance `le / (mu Ae) + g / (mu0 (a + g)²)`, where `a = sqrt(Ae)` is the side of a square leg and `a + g` allows for field spreading. Gaps wider than the leg have no solution.
- **Copper loss:** the steady part of each current uses the DC resistance, and the changing part uses Dowell's resistance for the actual number of layers. Copper is taken at the temperature limit.
- **Winding fit:** both windings share the window. The secondary is assumed to have the same copper area and layers as the primary, so its current is referred to the primary.
- **Temperature:** ambient plus total loss times the core's thermal resistance.

## Limits

This is a candidate-ranking tool, not a field solver. It leaves out leakage inductance, interleaving, heating near the gap, insulation and margins, capacitance, core loss for non-sinusoidal waves, AC resistance at multiples of the switching frequency, and losses outside the transformer. Check any candidate against real datasheets and measurements before building it.
