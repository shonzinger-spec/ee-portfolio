# Opus review required

This Prompt 62 project is ready for an independent fresh-context review. Please verify:

- Wet-bulb formula implementation and domain limits against the cited Stull paper.
- Cooling-load split, tower heat-rejection balance, COP/part-load model, equipment feasibility checks, PUE arithmetic, and dynamic-program switching objective.
- Re-run the synthetic profile, tests, and isolated economizer-disabled mutant. Confirm output metrics match `docs/verification.log`.
- Check that the result is described as a calibrated-input demonstration only, not site PUE savings or an operating recommendation.

Status: **pending Opus review**. This is not yet independently verified.
