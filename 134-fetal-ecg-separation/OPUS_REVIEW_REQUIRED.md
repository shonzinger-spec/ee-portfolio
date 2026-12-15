# Opus review required — Prompt 134

**Status: awaiting independent review. This is synthetic DSP only, not a fetal monitor or diagnostic device.**

Please review:

1. ICA centering/whitening, symmetric fixed-point update, decorrelation, convergence reporting, and component identity logic.
2. NLMS causality and normalized update, including the maternal reference path and its effect on fetal morphology.
3. Whether the processing path avoids using synthetic truth labels for component selection or sign orientation. Truth must appear only in offline scoring.
4. Whether the QRS detector and precision/recall/F1 calculations handle refractory periods and one-to-one event matching correctly.
5. Whether generated morphology, noise, and limitations are clearly separated from clinical signals and performance.
6. Whether the isolated maternal-component selection mutant demonstrates that the fetal separation gate can detect a critical selection error.

Review artifacts: `docs/verification.log`, `output/`, `tests/`, `tests/negative_gate.sh`, and `docs/model.md`. No independent Opus approval is recorded yet.
