# Model definition and limits

## Environment and array

Solar intensity uses `1361 W/m² / distance_AU²`, panel incidence is a prescribed sinusoidal orientation, and the eclipse schedule repeats 60 minutes lit plus 35 minutes shadowed. The synthetic mission ramps heliocentric distance linearly from 1.0 to 1.5 AU over 365 days while repeating that eclipse cycle; this is a constructed stress profile, not a physically propagated orbit.

The array is a 16 m² equivalent, 40 A / 120 V STC aggregate. The simplified single-diode current model responds to normalized irradiance, an assumed voltage temperature coefficient, temperature-scaled diode voltage, and a scalar degradation state. A grid search computes the synthetic plant MPP for evaluation. NASA describes inverse-square solar intensity and notes eclipse and lifetime degradation as spacecraft solar-array concerns; this model uses those broad effects without representing a specific cell or mission. References: [NASA Small Spacecraft Power Subsystems](https://www.nasa.gov/smallsat-institute/sst-soa/power-subsystems/), [NASA solar irradiance](https://earth.gsfc.nasa.gov/climate/projects/solar-irradiance/science).

## Dual estimators

- The outer scalar EKF estimates slow degradation from noisy current measurements using a finite-difference observation sensitivity and a random-walk process covariance. It is skipped in eclipse/very low light.
- The inner scalar EKF estimates maximum-power voltage from measured power and a smooth single-peak power-curve observation model. Perturb-and-observe independently adjusts the applied operating voltage.
- The generator uses seeded Gaussian sensor noise. True degradation advances under assumed calendar-aging plus inverse-square radiation-rate terms. These coefficients are chosen for visible one-year estimator behavior; they are not radiation dose models.

The estimation outputs are compared with synthetic plant truth to validate software behavior. The truth and estimator share model assumptions, so this comparison is not external validation.

## Known limits

No radiation spectrum, particle flux, shielding, displacement damage dose, cell technology, coverglass, thermal network, array topology, bypass diode, partial-string shadowing, high-fidelity eclipse geometry, battery/MPPT converter dynamics, or mission ephemeris is modeled. EKF noise covariances and process rates are hand-selected. This tool cannot size an array, establish degradation margin, or certify mission capability.
