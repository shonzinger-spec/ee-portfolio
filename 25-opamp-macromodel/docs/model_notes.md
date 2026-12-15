# Model notes and limits

The subcircuit is intentionally generic. Two buffered RC poles implement the open-loop path; `A0`, `FP1`, and `FP2` set its low-frequency gain and poles. A common-mode RC path is scaled by `CMRR`. `VOS` is a differential input voltage offset. `IBIAS` is the DC current drawn at each input. Each input's series resistor is selected using `R = EN²/(4 k T)`, yielding the requested white input voltage-noise density at the stated model temperature. Ngspice's noise analysis then reports integrated output noise over the requested band.

The output stage clips to the supply rails minus `VHEAD`, has `ROUT` output resistance, and limits sourced or sunk current to `IMAX`. It does not model slew rate, overload recovery, input common-mode limits, PSRR, distortion, correlated noise, temperature dependence beyond the resistor-noise calculation, or transistor-level behavior. The behavioral equations are intended for educational and early system-level exploration only.

## Verification performed

`docs/verification.log` records the actual ngspice and pytest runs. AC is measured in a unity follower and checks low- and high-frequency response plus noise analysis. Separate transient decks check the specified ±13.5 V swing boundary and 25 mA current limit. The mutant gate verifies the latter by removing only the current clamp in a temporary copy and observing the resulting overload.

## Opus review required

Please independently review the equations and SPICE dialect compatibility; check loop stability and the measured follower response; verify the noise source's density and integrated-noise interpretation; challenge common-mode/offset/bias-current behavior; inspect output source/sink polarity and current limiting; and confirm the acceptance tests could catch incorrect or inverted limits. Treat this as a generic behavioral prototype until that review is complete.
