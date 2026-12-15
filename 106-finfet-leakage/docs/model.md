# Leakage model and limitations

## Components

The subthreshold channel component is a thermionic exponential with an explicit slope factor, drain-induced barrier lowering (DIBL), thermal voltage, drain saturation factor, effective fin width, and inverse channel-length scaling. It is a compact trend model, not a calibrated BSIM-CMG implementation.

Source-to-drain tunneling uses a one-dimensional linearly tilted silicon barrier. Its WKB transmission is `exp[-(2/ħ) ∫ sqrt(2 m* (U(x)-E)) dx]`; the current is transmission times a configurable empirical prefactor and width/bias factor. The gate direct-tunneling proxy applies the same WKB action to a trapezoidal high-k barrier. A simple image-force lowering term depends on oxide field and dielectric constant. Static power is `VDD × (Isub + Isd_tunnel + Igate_tunnel)`.

WKB is used in compact leakage models for qualitative bias and geometry trends, but it may overestimate tunneling when complex band structure and wavefunction mismatch are important. See the discussion in [UC Berkeley EECS-2019-28, Chapter 3](https://www2.eecs.berkeley.edu/Pubs/TechRpts/2019/Archive/EECS-2019-28.pdf#page=62).

## Assumptions and non-goals

- The current prefactors, barrier heights, effective masses, oxide dimensions, DIBL coefficient, and slope factor are user-provided. The bundled sample is synthetic and not matched to a specific process or measured device.
- The source-drain barrier is a 1D triangular approximation, not self-consistent 2D/3D Poisson-Schrödinger or NEGF transport.
- The gate current is a reduced WKB proxy; it omits trap-assisted tunneling, interface states, multi-layer band offsets, full Fermi-window integration, and gate-stack calibration.
- Temperature affects the thermionic component; tunneling parameters do not include temperature-dependent bandgap or scattering calibration.
- Fin geometry affects effective width and gate area, but quantum confinement, mobility, parasitic resistance, variability, aging, and process corners are omitted.
- The result is a single-device illustrative static power estimate. It is not TCAD, foundry compact-model data, circuit power, reliability prediction, or signoff.
