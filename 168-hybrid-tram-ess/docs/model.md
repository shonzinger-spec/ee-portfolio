# Model description

Positive power drives the tram, negative power comes from braking. In each time step:

1. The demand passes through a first-order filter with a delay of 20 s. This is the battery's share.
2. The battery also brings the capacitor back to half charge, within about 120 s.
3. The capacitor takes the difference between demand and battery, as far as its power and charge allow.
4. The battery takes whatever is then left, as far as it can. It therefore never supplies power while braking energy is lost.
5. What remains is recorded as unserved driving demand or lost braking energy.

The filter uses the exact factor `1 − exp(−Δt/τ)`, so its behavior does not depend on the step.

A store that gives the power `P` loses the energy `P Δt/η`. One that takes it gains `P Δt η`. Both are limited by power and by the lowest and highest allowed charge.

Throughput is the sum of all energy in and out at the battery terminals. One full cycle is twice the usable capacity. For the comparison of sizes, the capacitor's power grows with its energy.

## Limits

This is an energy balance. It leaves out voltage, converters, heat, aging, other loads on the tram and real routes. It cannot size a real system or predict service life.
