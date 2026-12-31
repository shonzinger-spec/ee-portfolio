# Project spec

Model a peak-current-mode synchronous buck converter around an operating point, with inductor resistance, capacitor resistance, slope compensation and a PI voltage controller. Close the current loop, include its once-per-cycle sampling, and report the worst stability margins. Show the response to a load step. Check the model against a separate cycle-by-cycle switching simulation.

The small-signal model is R. B. Ridley's: `d = Fm (vc - Ri He(s) iL + kr vout)`, with

- `Fm = fs / (Ri (m1 + added ramp))`
- `He(s) = 1 - s T/2 + (s T/pi)^2`, the effect of sampling the current once per cycle
- `kr = Ri T / (2 L)`, the effect of output voltage on the current slope

The averaged load step leaves `He` out, because it is close to 1 well below half the switching frequency.
