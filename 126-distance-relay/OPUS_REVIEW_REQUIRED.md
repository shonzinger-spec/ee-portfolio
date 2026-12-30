# Review record

Status: **reviewed and corrected, 30 December 2026.** Reviewed by Claude, which also wrote the corrections. The corrections have not had a separate review.

## Findings

The Fourier estimator, RMS scaling, phase reference and mho circle are correct. Problems corrected:

- **Zone 1 tripped at once for faults it should leave to zone 2.** The changing window swept the impedance through zone 1. For a fault at the far end of the line this happened at 36 of 80 fault instants, and at 64 of 80 just beyond zone 1. The saved example used an instant that worked. Trips now wait for a settled phasor.
- **A fault moving between zones 2 and 3 never tripped.** One shared timer restarted at each change, although the notes described independent timers. Each zone now has its own.
- Sensor noise on a dead line tripped zone 1. A minimum current is now required.
- Backward reaches, and a zone 1 slower than zone 3, were accepted.
- Four of seven planted faults passed the tests. The gate now catches fifteen.

The zone 1 example now trips after 16.5 ms instead of 9.2 ms. That is the cost of waiting for a full cycle of fault data.

## Remaining limits

Only balanced faults on phase A are seen. There is no directional memory for a fault at the relay. DC offset, instrument-transformer error, off-nominal frequency and power swings are not modeled. The reaches and delays are not settings advice.
