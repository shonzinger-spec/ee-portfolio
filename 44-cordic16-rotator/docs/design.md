# Numeric format and pipeline

Input phase is an unsigned binary angle: 65536 codes represent one full turn. Output sine and cosine are signed Q1.15 values. Plus one becomes `0x7fff`, and minus one is `0x8000`. Internal x and y use Q2.30. The initial x is the inverse CORDIC gain in Q30. Fifteen shift-and-add stages use `atan(2^-i)` constants in 32-bit turn units, where 2^32 is a full turn. Folding keeps the rotation between 0 and 90 degrees, and sign pipelines restore the output quadrant. The result is rounded to the nearest Q1.15 step.

One register stage captures the input and fifteen stages rotate it, so a result appears 16 clock edges after its phase is accepted. A new phase can be accepted every clock. The RTL contains no multipliers or trigonometric operators.

## Accuracy

Against exact sine and cosine over all 65,536 phases, the largest error is 2.5 steps and the average error is zero. About half a step comes from rounding the output. The rest comes mainly from stopping after fifteen stages.

## Limits

The design synthesizes in Yosys, with 1,379 flip-flops. Timing has not been analyzed, and no hardware has been tested.
