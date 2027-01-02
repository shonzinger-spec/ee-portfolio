# Numerical model and limits

## Geometry and field solve

The domain is a rectangular 2D cross-section. The x and y dimensions are discretized with square spacing `grid_um`; the outer perimeter is held at zero volts and represents an ideal grounded enclosure. Rectangular signal conductors are aligned to grid nodes. The remaining nodes solve the discrete divergence equation `∇·(ε∇V)=0`. Each square cell has one permittivity, so layer boundaries lie exactly on grid lines. A link between two nodes takes half of its width from the cell on either side. Each conductor is excited to 1 V in turn; all other conductors and the enclosure are at 0 V.

The integrated normal displacement flux around conductor i gives charge per unit length. Repeating this for every excitation forms the Maxwell capacitance matrix C, with `Q = C V`. Reciprocity is enforced by averaging C with its transpose to suppress small numerical asymmetry. `C0` is computed using the same cross-section with every relative permittivity replaced by one.

For a quasi-TEM multiconductor line with nonmagnetic dielectrics, this implementation derives `L = μ0 ε0 C0⁻¹`. This relationship is documented in Clayton R. Paul, *Analysis of Multiconductor Transmission Lines*, 2nd ed., section 5.1; see [the publisher's book page](https://www.wiley.com/en-us/Analysis%2Bof%2BMulticonductor%2BTransmission%2BLines%2C%2B2E-p-9780470131541) and an accessible excerpt of the derivation [here](https://lshoshia.science.tsu.ge/antennas/%28Wiley%20Series%20in%20Microwave%20%26%20Optical%20Engineering%29%20Clayton%20R.%20Paul-Analysis%20of%20Multiconductor%20Transmission%20Lines%2C%202E%20%28Wiley%2C%202007%29-Wiley-IEEE%20Press%20%282007%29.pdf#page=191). The formula is a quasi-static/TEM approximation, not a general full-wave result.

## SPICE representation

The output represents the configured total length as ten equal coupled sections. Pins are all near ends, all far ends, then ground. Each section includes the DC resistance `ρ/(width × thickness)`, series self-inductors, pairwise mutual inductors through K elements, conductor-to-ground capacitance, and pairwise mutual capacitance, half of it at each end of a section. It has no dielectric loss or frequency dependence. In ngspice, the delay of a long resistive wire agrees with the known `0.38 R C` within 5%.

## Limitations requiring review

- The synthetic example has no measured stack-up or field-solver reference data.
- The enclosure is grounded on all four sides. That boundary changes return currents and capacitance; `sensitivity.csv` shows its effect.
- Rectangles and dielectric interfaces are staircased/aligned to a uniform grid. Results are grid-dependent; run finer and wider-domain convergence before use.
- Fields are solved for perfect conductors; DC resistance is added in the netlist only. No skin effect, surface roughness, vias, bumps, package launch, or substrate loss is included.
- The model assumes quasi-static fields and nonmagnetic material. It does not predict dispersive or full-wave behavior.
- Ten sections are enough while each is much shorter than a wavelength. Use more for long lines or very fast edges.
- Positive definiteness is checked, but this alone does not establish accuracy or signoff suitability.
