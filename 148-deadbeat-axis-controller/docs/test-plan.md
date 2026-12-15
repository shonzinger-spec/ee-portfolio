# Verification plan

- Prove numerically that the ideal closed-loop transition matrix is nilpotent after two updates.
- Choose a small reference requiring DAC-aligned unsaturated acceleration and verify position and velocity reach the target in two updates.
- Check positive/negative acceleration saturation maps to exact signed DAC endpoints and stays within limits.
- Run a larger saturated trajectory and check finite states and bounded integer output codes.
- Mutate away both acceleration and DAC clamps and require the hard-limit test to fail.
- Parse the trace CSV, JSON summary, and SVG output.

These checks validate a discrete mathematical simulator only. They do not validate a servo drive, industrial motion controller, safety function, or machine-tool behavior.
