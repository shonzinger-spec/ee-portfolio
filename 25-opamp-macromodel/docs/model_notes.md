# Model notes and limits

The subcircuit is intentionally generic.

- **Gain.** A current source charges the first RC pole; a second RC pole follows. `A0`, `FP1` and `FP2` set the low-frequency gain and the poles.
- **Slew rate.** The first stage's current is limited, smoothly, to the value that charges its capacitor at `SR`.
- **Overload.** When the first stage reaches the output swing limit, a second current holds it there, so it recovers as soon as the input does.
- **Common-mode rejection.** The error is the common-mode voltage divided by `CMRR`. It rises above `FCMRR` and levels off when rejection has fallen to 10.
- **Offset and bias.** `VOS` is a differential input offset. `IBIAS` is the current drawn at each input.
- **Noise.** Two input resistors together give `EN` at temperature `TNOISE`. All other resistors carry `noisy=0`, because they only shape the response.
- **Output.** It clips to the rails minus `VHEAD`, has `ROUT` output resistance, and limits its current smoothly to `IMAX`. Sourced current comes from `VP`, sunk current goes to `VN`, and `IQ` flows between them.

Some limits use `tanh` because hard corners made ngspice's starting-point search fail. In ngspice, a product inside braces after a division (`x/{ROUT*IMAX}`) gave a wrong value, so the file multiplies by `{1/(ROUT*IMAX)}`.

It does not model input common-mode range, supply rejection, distortion, current noise, 1/f noise, temperature dependence, or transistor-level behavior. It is for education and early system-level exploration only.
