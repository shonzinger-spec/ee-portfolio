# Simulation model and review scope

## Control

The voltage PI turns the difference between the voltage setting and the cell terminal into a current request. The smaller of that request and `current_limit_a` becomes the reference for the inner current PI. As the terminal nears the setting, the voltage request falls through the current limit, so control passes over without a step. Each integrator is held while its output is limited, unless the error would bring it back.

The cell answers current through its resistance, so `voltage_kp` times `cell_resistance_ohm` is the loop gain. Above 0.5 the configuration is refused, because the tests show the voltage loop then overshoots and can oscillate. For another cell, scale both voltage gains by one over its resistance; the tests check this from 0.02 to 1 ohm.

| Stop | Condition |
|---|---|
| `DONE` | in voltage control and below `cutoff_current_a` for `cutoff_hold_s` |
| `FAULT_OVERVOLTAGE` | terminal more than `overvoltage_margin_v` above the setting |

Both latch. There is no top-up charge afterwards.

## Plant

The averaged power stage is a first-order current actuator with a configurable time constant and hard current clamp. SOC integrates current over rated capacity. Open-circuit cell voltage is a linear illustrative map `3.0 V + 1.2 V * SOC`; terminal voltage adds `I * Rcell`. This deliberately small plant allows controller behavior to be inspected, but it is not a validated electrochemical model.

## Boundaries

The model omits cell polarization and diffusion, temperature, aging, cell imbalance, pack wiring, charger switching ripple, converter voltage/current limits beyond the abstract current clamp, sensing delay/noise, failed sensors, slow pre-charge of a deeply discharged cell, thermal management, and independent safety protection. PI gains are sample-time and plant dependent. Output plots and logs demonstrate only this software simulation. They are not evidence that the control is safe for real cells.
