# Review record

Status: **reviewed and corrected, 2 January 2027.** Reviewed by Claude, which also wrote the corrections. The corrections have not had a separate review.

## Findings

On data that vary around zero the method worked well. Problems corrected:

- **Ordinary readings gave a wrong model.** When values vary around a working level, such as 50, the result was wrong by 58% to 77%, without a warning. Averages are now removed first and stored with the model.
- **Data that cannot give an answer were accepted.** A constant input, two identical inputs or a few sine waves produced a wrong model. They are now refused with a reason.
- **The model was never tested on new data.** It now learns from the first 70% of the log and is tested on the rest, using only the inputs. In the example it explains 99% and 98% of the movement of the two outputs.
- **The choice of order was left to the user without help.** The program now suggests one and warns when it differs.
- Channels with very different units influenced the result. They are now scaled first.
- The reported covariances belong to the prediction error, not to the plant's own noise. The documents now say so, and a test confirms it.
- Seven of ten planted faults passed the tests. The gate now catches twenty-one.

## Remaining limits

The data are simulated. Only linear systems that do not change over time can be described. If the log was recorded while a controller was acting on the outputs, the result can be wrong. A slow drift is not removed, only the average. The suggested order is a hint and can fail with noisy data. No uncertainty is given for the matrices.
