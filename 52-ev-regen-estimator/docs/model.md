# Model and interpretation

## Longitudinal forces and energy split

For each prescribed cycle interval, acceleration is `Δv/Δt` and mean interval speed is used. Wheel force demand is

`F_wheel = m_eff a + 0.5 ρ Cd A v² + Crr m g`, with `m_eff = m (1 + rotational_mass_fraction)`.

`P_wheel = F_wheel v`; its negative part is the modeled braking power. Grade is omitted. At zero speed rolling force is set to zero. Regen is prioritized and bounded by a fade from full above 12 km/h to none below 5 km/h, motor shaft torque and power, a 97% driveline efficiency, a speed/torque efficiency map, battery charge-power limit, and SOC taper from 90% to 98%. When the battery is the limit, the motor torque that produces exactly that power is found. The friction brakes dissipate the remaining braking mechanical power. Recovered battery energy is the time integral of DC regen power. The battery supplies positive wheel power divided by 88%, plus 0.4 kW for accessories. Each trace row describes the second that ends at its time.

The simulator follows a prescribed speed trace; it does not close a feedback loop around wheel torque or establish that the modeled vehicle can track every point. This is an energy estimate under assumptions, not an actual vehicle result.

The output includes motor-shaft regenerative torque plus equivalent wheel-brake, regenerative-wheel, and friction-brake torques. The latter three share the wheel axis and their regenerative and friction components sum to the demanded wheel braking torque (for nonzero speed).

## Assumption provenance

The FTP-75 target trace is from the linked EPA source in `data/README.md`. Vehicle parameters and the motor/inverter efficiency map in `evregen/model.py` are explicit illustrative assumptions, not a measured or manufacturer map. Change these values for sensitivity analysis; results will change. There is no battery electrochemical, thermal, tire-slip, grade, brake-temperature, or driveability model.
