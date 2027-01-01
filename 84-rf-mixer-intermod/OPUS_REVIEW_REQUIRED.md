# Review record

Status: **reviewed and corrected, 1 January 2027.** Reviewed by Claude, which also wrote the corrections. The corrections have not had a separate review.

## Findings

The expansion is correct: every line matches the spectrum of the simulated waveform in nine different cases. Problems corrected:

- **Interference landing exactly on the wanted signal was reported as clean.** With inputs at 3 and 2 GHz, two unwanted products fall on the 1 GHz output. The program now gives their level separately, 18.6 dB below the wanted signal, and warns that no filter can remove them.
- **Other input frequencies that reach the same output were not considered.** The best known is the image: here 2.35 GHz comes out exactly like the wanted 2.45 GHz, and equally strong. `unwanted_inputs.csv` lists them with their levels.
- **The radio input was as strong as the local oscillator,** which is unusual. The example now uses 0.02 V and 0.50 V.
- Terms at the same frequency could be listed as two lines because of rounding. Tones with no signal were listed.
- A level of −300 dB stood for "none". It is now empty.
- Four of ten planted faults passed the tests. The gate now catches twenty.

## Remaining limits

The polynomial coefficients are invented. Real mixers switch, which a seventh-order polynomial describes poorly, so levels are not predictions. Only one radio tone is present at a time: two strong neighbors mixing with each other (third-order intercept) are not calculated. All inputs start in phase; other phases change how coinciding products add. Filters and noise are not included.
