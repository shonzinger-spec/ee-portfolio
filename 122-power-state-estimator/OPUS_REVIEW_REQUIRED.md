# Review record

Status: **reviewed and corrected, 2 January 2027.** Reviewed by Claude, which also wrote the corrections. The corrections have not had a separate review.

## Findings

The power equations, the weighting and the search for a bad reading were correct, and the stated errors match repeated simulated measurements. Problems corrected:

- **It did not say when it had no answer.** After thirty steps it returned whatever it had reached. This is now an error, and it may take up to 200 steps.
- **Readings that barely determine the grid were accepted.** In one case an angle was uncertain by almost eight radians without a word. This is now an error.
- **It did not say when a bad reading remained.** What could not be settled is now listed, including two readings that disagree and have no third to decide between them.
- **A meter that nothing else confirms looked perfect.** Its error can never be seen. Such meters are now named.
- **A meter at the far end of a line crashed the program,** and with two parallel lines the first was always used. Both now work; parallel lines must be told apart with `branch`.
- Missing readings gave a confusing error, and lines without resistance, such as many transformers, were refused.
- Seven of ten planted faults passed the tests. The gate now catches twenty-two.

The result of the example is unchanged.

## Remaining limits

The five-bus grid and its readings are invented, and the program has not been compared with a standard IEEE test grid or other software. Several bad readings that agree with each other can still mislead it. About 4% of snapshots without any bad reading lose a good one, because the limit of three is sometimes passed by chance. A wildly wrong voltage reading, such as a negative one, can leave it without an answer.
