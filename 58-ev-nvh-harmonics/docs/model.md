# Model and interpretation

## Motor

The electrical angle is `θe = 2π fe t`. Two force waves repeat 6 and 12 times per electrical cycle, with amplitudes proportional to `iq² / (1 + (iq/Isat)²)` and fixed phases. An effective radius turns their sum into torque ripple. `iq` is the real current, including the injection. Average torque is `kt iq - k3 iq³`, so it levels off at high current.

## Controller

For the requested current, the controller calculates the 6th- and 12th-order currents that leave no torque at either order. Because those currents also change the force, it corrects them repeatedly until nothing is left. The product of injection and force still creates weaker ripple at orders 18 and 24, which it does not address.

Real current follows a command after one control period of delay, a hold until the next command, and a first-order current loop. Commands are advanced and enlarged to offset all three. The total current is kept within its limit in both directions.

`ControllerError` gives the controller a wrong rotor angle, force size or current-loop time constant, while the motor stays the same.

## Mount

The residual torque drives a single-mode torsional mount, solved exactly for torque that changes linearly within each step. Its angular acceleration times a radius is the vibration proxy. The plant runs ten steps per control period.

## Limits

The model does not include identification of motor parameters, flux weakening, inverter voltage limits, a spatial finite-element model, cabin acoustics, or sensor noise. Results are comparisons within a synthetic model, not measured dB, sound pressure, or production improvement claims.
