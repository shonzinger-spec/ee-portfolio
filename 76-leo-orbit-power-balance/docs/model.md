# Orbit and power model

## Circular orbit and eclipse

The Kepler period is `T = 2π sqrt(r³/μ)` using the Earth gravitational parameter and equatorial radius stated in `orbit/model.py`. Orbit orientation and a fixed Sun right ascension/declination produce an orbit-plane beta angle. For a cylindrical Earth shadow, the eclipse half-angle is

`ψ = acos(sqrt(1 − (R_E/r)²) / cos(β))`

when the ratio is at most one; otherwise the orbit has no eclipse. Eclipse duration is `T ψ/π`. For 550 km altitude and beta 0°, this implementation reports a 95.65 minute orbit, 35.61 minutes in eclipse, and 60.04 minutes sunlit. The geometry assumes a point Sun and cylindrical shadow.

## Energy balance

Solar power is `1361 W/m² × area × efficiency × (1−degradation) × incidence / distance_AU²` outside eclipse. Payload demand includes a recurring communication window. Battery energy is integrated with separate charge and discharge efficiencies and clipped at configured SOC bounds. Unmet load is explicitly accumulated once the battery reaches its minimum SOC. Positive `battery_power_w` means discharge; negative means charge.

## Limits and references

The Earth parameter values use standard geodetic/astronomical constants; see [IAU numerical standards](https://iau-a3.gitlab.io/NSFA/NSFA_cbe.html) and the [IERS numerical standards table](https://ilrs.gsfc.nasa.gov/docs/1996/iers_1996_conventions.pdf#page=22). The orbit and eclipse model remains a simple circular two-body/cylindrical-shadow approximation and is not suitable for mission operations, ephemeris, eclipse-season planning, or a flight power budget. Battery capacity, efficiencies, array size, incidence, degradation, and load profiles are illustrative.
