# Optimization model

For each car `i` and time step `t`, charging power `c` and feeding power `d` are the unknowns. Both are measured at the grid connection and are zero while the car is away.

```text
stored energy after t:   E = E_start + Σ (η_c c − d/η_d) Δt
lowest cost:             Σ [price (c − d) + wear (c + d)] Δt
```

Rules: stored energy stays between 10 and 95 % of capacity; each car reaches its target before it leaves; energy in plus out per car stays within its limit; all cars together stay within the import and export limits of the connection.

This is a linear program, solved with HiGHS. Because prices are not negative and every kWh costs wear, no car charges and feeds at the same time.

Arrival and departure are given in hours and must fall on a time step.

## Compared cases

- **Charge at once:** full power from arrival until the target is reached. If the connection is full, cars that leave first go first.
- **Best hours:** the same optimization, with feeding switched off.
- **Also feed the grid:** the full optimization.
- **No higher peak:** the full optimization, with the import limit set to the peak of charging at once.

Costs are counted the same way in all cases.

## Limits

Everything is known in advance. Real chargers often work in fixed steps and need a minimum power. Grid fees, taxes, local voltage problems and real battery aging are left out.
