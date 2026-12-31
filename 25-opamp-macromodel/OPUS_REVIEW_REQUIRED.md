# Review record

Status: **reviewed and corrected, 31 December 2026.** Reviewed by Claude, which also wrote the corrections. The corrections have not had a separate review.

## Findings

The gain, both poles, offset, swing limits and current limit are correct. Problems corrected:

- **Total output noise was about 11 times too high.** Resistors used only to shape the frequency response added noise of their own. The logged figure falls from 84 µV to 5.4 µV.
- **Each input carried the full stated noise,** so the pair gave 1.4 times the stated value. The two together now give it.
- **Common-mode rejection improved with frequency.** In real parts it gets worse. It now falls above 1 kHz.
- **After an overload the output stayed stuck for about 6 ms.** The first stage kept charging far past the output limit. It now stops there, and recovery takes about 13 µs.
- **There was no slew-rate limit.** One is now included, 1 V/µs by default.
- **Load current came from ground.** It now comes from the positive supply or returns to the negative one, and an idle current is included.
- The tests mostly checked that names appeared in the file. They now measure each effect in ngspice.
- Nine of ten planted faults passed the tests. The gate now catches nineteen.

## Remaining limits

This is not a model of a real part. Input range, supply rejection, distortion, current noise, 1/f noise and temperature effects are not included. The noise setting `TNOISE` must match the simulation temperature. Only ngspice was used; other SPICE programs may not accept `noisy=0`. Without ngspice the tests are skipped, not passed.
