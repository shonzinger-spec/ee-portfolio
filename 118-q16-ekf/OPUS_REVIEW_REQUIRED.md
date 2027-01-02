# Review record

Status: **reviewed and corrected, 2 January 2027.** Reviewed by Claude, which also wrote the corrections. The corrections have not had a separate review.

## Findings

Within its real range the filter was correct and close to a floating-point version. Problems corrected:

- **It worked only up to about 181 µV, not 32,768.** The square of the offset did not fit its number format. At 1,000 µV the estimate was wrong by 620 µV, and the filter still reported success. The square is now divided before it is stored. The filter works up to about 11,500 µV, where the second channel itself reaches the limit of the format.
- **A step that hit a limit still counted as good.** It is now refused, and the estimate stays as it was.
- **The matrix inverse could be badly wrong for large or small values** without a warning. It now keeps full precision and refuses what does not fit.
- The filter starts at zero. That first jump is too large above about 5,000 µV, so it can now start at the first reading.
- Division was not rounded, unlike multiplication.
- Eight of ten planted faults passed the tests. The gate now catches twenty-one.

The tests now compare every arithmetic operation, 20,000 inverses and whole filter runs with floating point. The filter differs by at most 0.005 µV.

## Remaining limits

The signals are simulated, and the curve of the second channel is invented. The noise settings are examples and are looser than the simulated noise, so the drift estimate moves about more than it needs to. Speed and memory use on a small processor have not been measured; the code uses 64-bit integers, which are slow on 8- and 16-bit processors.
