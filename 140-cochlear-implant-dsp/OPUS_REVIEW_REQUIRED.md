# Review record

Status: **reviewed and corrected, 30 December 2026.** Reviewed by Claude, which also wrote the corrections. The corrections have not had a separate review.

## Findings

Framing, selection order, level limits and event timing are correct. Problems corrected:

- **High sounds were understated.** Each band's strength was averaged over its width, and high bands are wider. A 4,600 Hz tone 2.5 times stronger than a 430 Hz tone lost the choice of strongest band. Band power is now added, so an envelope is the RMS value of the sound in the band and equal tones give equal envelopes.
- **Some channels could never respond.** With 22 or 24 channels, one band contained no frequency bin and was always silent. Such settings are now refused.
- **Faint noise counted as sound** and filled all six channels. The noise floor is now 0.005 RMS (46 dB below full scale), and quiet bands are left unselected.
- The README described a moving tone and a two-tone input. The example has three tones at fixed pitches that rise and fall in loudness.
- All eleven planted faults passed the tests. The gate now catches seventeen.

The level reference changed from 0.08 to 0.25 to match the new scale, and the example now produces 659 events instead of 894.

## Remaining limits

A tone near a band edge is shared by both bands. At 1,850 Hz, the example's middle tone is one of these. The lowest band holds a single frequency bin. There is no smoothing of the selection between frames. This is not an implant control signal, and nothing here has been tested for hearing.
