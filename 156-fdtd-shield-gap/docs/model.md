# Numerical model

## TMz Yee update

The fields are `Ez`, `Hx`, and `Hy` in a uniform 2D Cartesian grid in free space. Electric and magnetic components are spatially staggered and the magnetic update is offset by half a time step. In compact form:

`Hx^(n+1/2) = Hx^(n-1/2) - (dt/(mu0 dx)) (Ez[j+1]-Ez[j])`

`Hy^(n+1/2) = Hy^(n-1/2) + (dt/(mu0 dx)) (Ez[i+1]-Ez[i])`

`Ez^(n+1) = Ez^n + (dt/eps0) (dHy/dx - dHx/dy) - (dt/eps0) Jz^n`.

The source is a soft, point-sampled sinusoidal z-current with an exponential ramp. A rectangular PEC wall is imposed by setting `Ez=0` at each wall cell each update. The configured opening removes a short segment from the right-side PEC mask.

The time step is `dt = s dx/(c sqrt(2))` with `0 < s <= 1`; this respects the 2D free-space Courant limit for the square grid. The outside boundary uses the first-order Mur absorbing approximation, with corners held at zero. Peak envelope is sampled after the first half of the simulation. The reported outside/inside ratio is a simple grid-domain indicator, not shielding effectiveness in dB and not a standards metric.

## Claim boundary

This suppresses one spatial dimension and all but TMz polarization. PEC metal is ideal and zero-thickness on the grid. The example does not model 3D fields, finite conductivity, dielectric materials, slots beyond the specified gap, seams, cables, connectors, frequency-dependent losses, or test chamber effects. Grid dispersion, staircasing, Mur reflection, source discretization, and finite simulation time affect results. Treat the map only as a qualitative numerical demonstration.
