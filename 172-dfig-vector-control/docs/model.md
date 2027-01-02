# Generator model and control

All electrical quantities are complex numbers in a frame that turns with the grid (`ω = 2π·50`). Their size is the peak value of one phase; rotor values are referred to the stator.

```text
dψs/dt = vs − Rs is − jω ψs
dψr/dt = vr − Rr ir − j(ω − p Ω) ψr
J dΩ/dt = Pwind/Ω + T,     T = 1.5 p Im(ψs* is)
ψs = Ls is + Lm ir,        ψr = Lm is + Lr ir
```

Power to the grid is the stator power `−1.5 Re(vs is*)` plus the rotor power `−1.5 Re(vr ir*)`. The converter between rotor and grid is taken as lossless.

The equations are solved with a fourth-order Runge-Kutta method. The stator flux swings at 50 Hz and is only lightly damped. A simple Euler step adds `ω²Δt/2` to its growth rate, which is more than the damping at any practical step.

## Turbine

`Cp(λ) = 0.22 (116 u − 5) exp(−12.5 u)` with `u = 1/λ − 0.035`. The best value, 0.438, lies at `λ = 6.32`. The requested power is the power the turbine would give at this best ratio for the present rotor speed. If the wind is stronger, the turbine gives more than requested and speeds up, until both agree. Copper losses keep it slightly below the best speed. Above rated power, turbine power is simply cut off.

## Controller

It runs once per step (5 kHz) in a frame aligned with the stator flux.

1. The requested total power is divided between stator and rotor by the ratio of synchronous speed to actual speed. Two integrals correct what is left of the active and reactive error.
2. This gives the target of the rotor current, limited in size.
3. A proportional-integral controller sets the rotor voltage. The voltage caused by slip is added in advance. The voltage is limited in size, and the integrals wait while a limit is active.

## Limits

Left out: converter switching, the DC link, blade angle control, twisting of the shaft, magnetic saturation, temperature, grid faults and protection, sensor errors. Machine values are typical for 2 MW but not measured.
