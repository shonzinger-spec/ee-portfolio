# Switching model

## Gate

With `R` the sum of gate resistor, driver and internal resistance:

| Edge | Charge moved | Driving voltage |
|---|---|---|
| Current rises | source charge between threshold and plateau | on voltage minus the middle of the two |
| Voltage falls | Miller charge | on voltage minus plateau |
| Voltage rises | Miller charge | plateau minus off voltage |
| Current falls | as for rising | middle minus off voltage |

Each time is `charge × R / voltage`. While the voltage rises, the load current must also charge both output capacitances, so this takes at least `2 C V / I`.

## Spike

When the voltage has reached the bus, the transistor current falls in a straight line. The current in the loop inductance cannot follow at once and charges the output capacitance:

```text
L di/dt = −R i − u
C du/dt = i − i_transistor        u: voltage above the bus
```

The circuit is linear. It is solved exactly for 1 A and scaled to any current.

## Loss of one switching period

- Turn-on: overlap of current and voltage, less the voltage across the loop inductance; recovery charge times bus voltage; charge of both output capacitances, `C V²`.
- Turn-off: overlap while the voltage rises, less `C V²` which goes into the capacitances without loss, but never below zero; overlap while the current falls, including the spike.

Losses are averaged over half a sine wave. In each half-bridge one transistor switches against the current per period; its partner changes at almost zero voltage. Three phases with `n` half-bridges in parallel give `3 n f (E_on + E_off)`.

Conduction loss is `3 I_rms² R / n`. Gate loss is total gate charge times gate swing times frequency for all `6 n` transistors.

## Choice

Loss grows with the resistor. The best value is the smallest that keeps both limits at the peak current. It is found exactly between two points of the sweep.
