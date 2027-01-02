# Harmonic model

## Racks

Each power supply draws a fundamental current and fixed shares of odd harmonics. All supplies have the same wave shape, each slightly early or late. A time shift that turns the fundamental by `δ` turns harmonic `h` by `h δ`. With a spread of 0.05 rad, 97 % of the 5th harmonic remains when all racks are added, 86 % of the 11th and about half of the 25th.

Across the three phases, harmonics 3, 9, 15 ... are in step and add up in the neutral conductor.

## Supply

Short-circuit power `S` sets the size of the supply impedance, `V²/S`, and the ratio of reactance to resistance divides it. At harmonic `h`, reactance is multiplied by `h` and resistance by `√h`.

At the connection point, source, capacitor and load meet:

```text
V = (Vs/Zs − I_load) / (1/Zs + jhωC)
I_supply = (Vs − V)/Zs
```

Without resistance, capacitor and supply would swing at `h = √(V²/(X Q))`, for capacitor power `Q`. In the example this is 11.1.

Below the connection point, each transformer, distribution unit, busway and cable lowers the voltage by its current times its impedance.

## Limits applied

The row of current limits depends on short-circuit current over demand current. Single harmonics, and all together, are given in percent of the demand current. Even harmonics up to the 6th get half. Voltage limits for this voltage level are 5 % each and 8 % together.

## Limits of the model

Racks are fixed current sources. A strong voltage disturbance would change what they draw, so the 23 % show that there is a serious problem rather than its exact size.
