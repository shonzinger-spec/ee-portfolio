# Model definition and limits

## Environment and array

Solar intensity uses `1361 W/m² / distance_AU²`, panel incidence is a prescribed sinusoidal orientation, and the eclipse schedule repeats 60 minutes lit plus 35 minutes shadowed. The synthetic mission ramps heliocentric distance linearly from 1.0 to 1.5 AU over 365 days while repeating that eclipse cycle; this is a constructed stress profile, not a physically propagated orbit.

The array is a 16 m² equivalent, 40 A / 120 V STC aggregate. The simplified single-diode current model responds to normalized irradiance, an assumed voltage temperature coefficient, temperature-scaled diode voltage, and a scalar degradation state. The true peak is solved from the curve's own equation for evaluation. NASA describes inverse-square solar intensity and notes eclipse and lifetime degradation as spacecraft solar-array concerns; this model uses those broad effects without representing a specific cell or mission. References: [NASA Small Spacecraft Power Subsystems](https://www.nasa.gov/smallsat-institute/sst-soa/power-subsystems/), [NASA solar irradiance](https://earth.gsfc.nasa.gov/climate/projects/solar-irradiance/science).

## Dual estimators

- **Degradation.** Once a day the panel runs at half its estimated open-circuit voltage for one step. There the current is nearly the full photocurrent, so it depends on light and aging but hardly on temperature. A scalar Kalman filter compares the average of sixteen readings with the panel model.
- **Peak-power voltage.** The operating voltage alternates 1 V either side of the estimate. The difference in power between two readings gives the slope of the power curve, which is zero at the peak. A second scalar filter uses that slope to estimate a voltage correction to the peak predicted by the panel model. Pairs that span an eclipse are not used.
- The estimator sees only measured voltage, current, power, light and temperature. Light and temperature sensor errors can be set in `Config`.
- True degradation advances with calendar aging plus an inverse-square radiation term. The coefficients are chosen for visible one-year behavior; they are not radiation dose models.

The estimation outputs are compared with synthetic plant truth to validate software behavior. The truth and estimator share model assumptions, so this comparison is not external validation.

## Known limits

No radiation spectrum, particle flux, shielding, displacement damage dose, cell technology, coverglass, thermal network, array topology, bypass diode, partial-string shadowing, high-fidelity eclipse geometry, battery or converter dynamics, or mission ephemeris is modeled. Filter noise levels and process rates are hand-selected. This tool cannot size an array, establish degradation margin, or certify mission capability.
