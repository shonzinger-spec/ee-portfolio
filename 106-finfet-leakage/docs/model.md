# Leakage model and limitations

## Barrier

The channel potential relaxes towards the value set by the gate over the natural length `λ = sqrt(εsi/(2εox) · (1 + εox t/(4 εsi d)) · t d)` of a double-gate transistor (Suzuki and others, 1993), with fin thickness `t` and insulation thickness `d`. It is 1.88 nm for the example. The band edge along the channel is then

`U(x) = top − [Us sinh((L−x)/λ) + Ud sinh(x/λ)] / sinh(L/λ)`

`top` is the barrier of a very long channel minus the gate voltage. `Us` and `Ud` are its heights above the source and the drain. Energies are counted from the source's Fermi level. Short channels therefore have a lower and thinner barrier, and a higher drain voltage lowers it further.

## Currents

- **Channel:** Landauer's formula without scattering, `I = 2 gv q/h · W ∫ T(E) [M(E) − M(E + Vdd)] dE`. `M` counts filled states moving across the width. `T` is one above the barrier and the WKB value `exp[−(2/ħ) ∫ sqrt(2 m (U−E)) dx]` below it. The first part is reported as *over the barrier*, the second as *through the barrier*.
- **Gate:** one reference current density (1 A/cm² at 0.7 V and 1.3 nm) is scaled with voltage and with the WKB value of the sloped insulation barrier. It flows where the gate overlaps the drain. With the transistor off, the channel itself has almost no voltage across its insulation.
- Width is both sides and the top of the fin. Static power is supply voltage times total current.

## Checks

The tests compare the barrier with its differential equation, tunneling with exact formulas for flat and sloped barriers, filled states with direct integration, and the current over a high barrier with the textbook result for a ballistic transistor. The voltage swing of a long channel reaches the ideal limit.

WKB may overestimate tunneling when complex band structure and wavefunction mismatch are important. See the discussion in [UC Berkeley EECS-2019-28, Chapter 3](https://www2.eecs.berkeley.edu/Pubs/TechRpts/2019/Archive/EECS-2019-28.pdf#page=62).

## Assumptions and non-goals

- Barrier heights, masses, dimensions and the gate reference current are inputs. The bundled sample is not matched to a process or a measured device.
- The barrier is not solved together with the charge in the channel, and not in three dimensions. At 5 and 6 nm the two ends overlap strongly and the formula is least reliable.
- The gate current leaves out defects, layered insulation and the overlap at the source.
- Quantum confinement, scattering, series resistance, band-to-band tunneling at the drain, variability and aging are omitted. Temperature does not change the barrier itself.
- The model is for a transistor that is off: gate voltage from zero to just below the barrier, channels up to 20 nm.
- This is not TCAD, foundry compact-model data, circuit power, a reliability prediction or signoff.
