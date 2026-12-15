# Simulation model and review scope

## Control

The outer voltage PI creates a CV current request bounded from zero to `current_limit_a`. The CC request is the configured maximum current. A cubic smoothstep (`3x² - 2x³`) blends CC to CV across the configured terminal-voltage transition band, so its endpoints have zero slope. On first CV influence, the voltage integrator is initialized to make its PI output track the previous current request. The voltage integrator is conditionally updated only when unsaturated or when its error drives it out of saturation. The inner current PI tracks the blended reference and its integrator uses conditional anti-windup at the charger current limits.

## Plant

The averaged power stage is a first-order current actuator with a configurable time constant and hard current clamp. SOC integrates current over rated capacity. Open-circuit cell voltage is a linear illustrative map `3.0 V + 1.2 V * SOC`; terminal voltage adds `I * Rcell`. This deliberately small plant allows controller behavior to be inspected, but it is not a validated electrochemical model.

## Boundaries

The model omits cell polarization and diffusion, temperature, aging, cell imbalance, pack wiring, charger switching ripple, converter voltage/current limits beyond the abstract current clamp, sensing delay/noise, thermal management, fault handling, and safety protections. PI gains are sample-time and plant dependent. Output plots and logs demonstrate only this software simulation. They are not evidence that the control is safe for real cells.

## Opus review required

Independently assess the loop ordering, blend continuity, bumpless integrator tracking, both anti-windup conditions, discrete-time stability, current and voltage limits, overshoot metric, and SOC/terminal-voltage plant assumptions. Confirm the current-limit mutant is rejected and that the report does not imply hardware safety.
