# Model and equations

## Event sequence

At `t = 0` the utility source is lost and the full 2 MW load remains on the islanded bus. The flywheel converter ramps up to carry it. Two engine-generators receive start commands at 0.5 and 1.5 s, crank for 1.5 s and run up for 2 s. Each stays open until its phase is within 10 degrees and its frequency within 0.1 Hz of the bus. After closure the first engine picks up the load over 0.75 s, and the second covers anything beyond the first one's rating. Spare engine power recharges the flywheel.

## Dynamics

Flywheel energy and speed: `E = 1/2 J ω²`. Giving power, `dE/dt = -P/η`; recharging, `dE/dt = -P η` with `P` negative. The rotor stops at its minimum speed. The converter follows its target with a 25 ms lag, a 100 MW/s limit and a 2.5 MW rating. Its target is the load not carried by engines plus 2 MW for each hertz the frequency is below nominal.

Bus frequency: `df/dt = f0/(2 H Sbase) · (Pgen + Pflywheel - Pload - D (f - f0))`. Power is in MW, `H` in seconds, `Sbase` in MW and `D` in MW/Hz (load falling with frequency). If the frequency moves 3 Hz from nominal, protection trips: the load is lost and the run records it.

Synchronizing: once at rated speed, the governor follows the bus frequency plus a trim of up to 0.5 Hz that turns the phase error toward zero. The error and the trim are evaluated at the same instant, so the result does not depend on the time step.

## Default parameter set

The source code `Config` is authoritative. The phase error on reaching rated speed is an input; the tests cover the full circle.

## Limitations

This is not an EMT solver. It does not represent machine reactance, power swings, voltage control, diesel combustion, bearing losses, DC-link dynamics, UPS transfer, or facility protection. It is useful for checking equation signs, energy limits and event ordering, not for sizing or operating a real installation.
