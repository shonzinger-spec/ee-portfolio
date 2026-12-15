# Model and equations

## Event sequence

At `t = 0`, the modeled utility source is lost and the full critical load remains on the islanded bus. The flywheel converter ramps to load-following power, limited by inverter rating and rotor speed. Two diesel generator sets receive start commands at configured offsets, pass through crank and linear speed run-up, and stay open until a synchronizer verifies phase, frequency, and voltage. After closure, a ramp-limited dispatch controller assigns the load to generators in priority order; the flywheel covers the remaining demand.

## Dynamics

Flywheel rotor energy and speed:

`E = 1/2 J ω²`, `dE/dt = -P_elec / η`, and `rpm = ω · 60/(2π)`.

The rotor is bounded at its minimum speed. The converter output is bounded by its nameplate power and uses a finite response time and slew rate.

Reduced bus-frequency swing equation:

`df/dt = f0/(2 H Sbase) · (Pgen + Pflywheel - Pload) - D · (f - f0)`.

Power is in MW; `H` is in seconds; `Sbase` is in MW; `D` is an assumed frequency-response coefficient. Generator rotor electrical phase is integrated from its instantaneous frequency. A breaker may close only when phase error, frequency error, and voltage magnitude are within configured thresholds.

## Default parameter set

The source code `Config` is authoritative: 2 MW critical load, 5 MW bus base, 4 s bus inertia, 120 kg·m² flywheel inertia, 6000 rpm initial and 3600 rpm minimum, 2.5 MW converter, 94% conversion efficiency, two 2.5 MW generator sets, start offsets 0.5/1.5 s, 1.5 s crank, 2 s run-up, and a 0.75 s power ramp. Generator phase error is initialized relative to the live bus at rated speed to isolate the synchronizer behavior; this simplifies the physical engine-start rotor trajectory and should be reviewed.

## Limitations

This model is not an EMT solver and does not represent machine subtransient reactance, voltage magnitude control, diesel combustion, flywheel bearing/windage losses, DC-link dynamics, UPS transfer, or facility protection. Generator run-up and phase trim are simplified control assumptions. Synthetic phase offsets only exercise the interlock. The transient is useful for checking equation signs, energy limits, event ordering, and high-level control response, not for sizing or operating a real installation.
