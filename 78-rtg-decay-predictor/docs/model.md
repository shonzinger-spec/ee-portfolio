# RTG model equations and assumptions

## Pu-238 source

For a pure Pu-238 mass input, atoms are `N = m N_A / M`; activity is `A(t)=λN(t)` with `λ=ln(2)/T_half`; remaining activity and decay heat use `exp(-λt)`. Heat is activity times 5.593 MeV per decay, which gives 0.568 W/g. The default half-life is 87.7 years. NASA describes Pu-238 RTGs as converting natural decay heat through thermocouples, reports an approximately 88-year half-life, and cites about 0.56 W thermal per gram in a NASA planning report. Sources: [NASA About Pu-238](https://science.nasa.gov/planetary-science/programs/radioisotope-power-systems/about-plutonium-238/), [NASA 37th NASA/DoD PNT Advisory Board report](https://www.nasa.gov/wp-content/uploads/2024/01/37-npas-final-report-1.pdf#page=93), [NASA RTG technology overview](https://ntrs.nasa.gov/api/citations/20160001769/downloads/20160001769.pdf#page=17).

The mass input means pure Pu-238-equivalent mass, not PuO₂ pellet mass or total fueled-clad mass. The model does not calculate isotope mixtures, daughter products, shielding, dose, or fuel fabrication.

## Reduced thermocouple model

Heat falls with isotope decay. The temperature difference is the one that balances heat at the hot side: `Pheat = K ΔT + S I T_hot − I² R/2`. The first term leaks through the thermocouples, the second is carried by the current (Peltier heat), and the third is half of the resistive heat, which returns. `K` is set so that the starting point is 600 K, and stays constant. A converter that would need a negative `K` is refused, because it would produce more than the fuel heat allows. With little power taken and constant properties, ΔT is proportional to heat and output to its square. Mean junction temperature modifies the Seebeck coefficient and resistance. The reported Seebeck fraction is relative to the start. Seebeck aging is `S_age=S0 exp(-kS t)` and material resistance ages as `R_age=R0 exp(kR t)`. Open-circuit voltage is `N_pairs S(t) ΔT`; electrical power assumes matched load, `Pmax=Voc²/(4R)`.

The number of pairs changes voltage and resistance but not power. The baseline internal resistance is calibrated so the initial electrical output equals the configured 120 W. The default Seebeck and resistance drift rates (0.08%/year and 0.15%/year) are demonstrative assumptions; they are not fitted to an RTG material, mission, test, or NASA flight telemetry. NASA notes that electrical output decline combines radioisotope heat loss and thermocouple degradation, but this project does not infer a material aging law from that observation.

## Interpretation

The 50-year curve is a reproducible model demonstration. It should not be used to predict a real RTG, mission lifetime, thermal environment, conversion efficiency, nuclear inventory, or safety characteristic without a validated generator design, material data, and measured degradation history.
