# Verification plan

- Verify block-Hankel block-row/channel ordering with an explicit 2-channel matrix.
- Reject out-of-bounds windows, sample-count mismatch, and under-sized records.
- Identify a deterministic synthetic 2-input/2-output plant under process and observation noise; compare 16 Markov parameters across realizations and bound in-sample output RMSE.
- Check Q, S, and R dimensions and symmetry; check Q and R positive semidefinite within floating point tolerance.
- Verify seeded simulations are reproducible.
- Verify named CSV columns are read in caller-specified order and missing/nonnumeric columns fail.
- Replace the past-data projection with an unrelated subspace and require the transfer-behavior test to fail.
- Run both the generated-data CLI and the CSV-ingestion CLI, parse JSON/CSV outputs, and check matrix dimensions.

Every numerical result here is synthetic. There is no field measurement, industrial validation, closed-loop safety result, or certified system-identification claim.
