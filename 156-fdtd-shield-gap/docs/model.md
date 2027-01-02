# Numerical model

## TMz Yee update

The fields are `Ez`, `Hx`, and `Hy` in a uniform 2D Cartesian grid in free space. Electric and magnetic components are spatially staggered and the magnetic update is offset by half a time step. In compact form:

`Hx^(n+1/2) = Hx^(n-1/2) - (dt/(mu0 dx)) (Ez[j+1]-Ez[j])`

`Hy^(n+1/2) = Hy^(n-1/2) + (dt/(mu0 dx)) (Ez[i+1]-Ez[i])`

`Ez^(n+1) = Ez^n + (dt/eps0) (dHy/dx - dHx/dy) - (dt/eps0) Jz^n`.

Inside the box a conductivity `absorption_s_m` is added to the last equation, averaged over the step. It stands in for the box's contents. The default of 0.001 S/m is an assumption.

The source is a soft, point-sampled sinusoidal z-current with an exponential ramp. A rectangular PEC wall is imposed by setting `Ez=0` at each wall cell each update. The configured opening removes a short segment from the right-side PEC mask.

The time step is `dt = s dx/(c sqrt(2))` with `0 < s <= 1`; this respects the 2D free-space Courant limit for the square grid. The outside boundary uses the first-order Mur absorbing approximation, with corners held at zero. 
## Amplitude and shielding

The amplitude at the source's frequency is taken over windows of four periods. The run ends when it changes by less than `settle_tolerance` from one window to the next at all three probes, or after `max_steps`. In the second case the summary says that the field has not settled.

Shielding at a point is `20 log10(field without the box / field with the box)`. The summary gives it at the far probe, and its lowest and middle value over all cells at least ten cells away from the box and from the edge of the grid. It is not a standards metric.

## Checks

The tests compare the open field with the exact field of a line current, and the field in a closed, absorbing box with the sum of its modes. Halving the grid step changes the example's field at the far probe by about 2%, or 0.2 dB.

## Claim boundary

This suppresses one spatial dimension and all but TMz polarization. PEC metal is ideal and zero-thickness on the grid. The example does not model 3D fields, finite wall conductivity, dielectric materials, slots beyond the specified gap, seams, cables, connectors, frequency-dependent losses, or test chamber effects. Grid dispersion, staircasing, Mur reflection, source discretization, and finite simulation time affect results. Treat the map only as a qualitative numerical demonstration.
