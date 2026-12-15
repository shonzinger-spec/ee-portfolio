# Numeric format and pipeline

Input phase is unsigned binary-angle measure: 65536 codes represent one full turn. Output sine and cosine are signed Q1.15 values, with positive unity saturated to `0x7fff` and negative unity represented as `0x8000`. Internal x/y values use Q2.30 storage; the initial x is the inverse CORDIC gain in Q30. Fifteen unrolled shift/add rotation stages use `atan(2^-i)` constants in 16-bit turn units. Quadrant folding keeps the rotation angle within [0, 90 degrees] and sign pipelines restore the correct output quadrant.

There are 15 iterative pipeline stages following the input capture register. One valid phase can be accepted each clock. The testbench-only reference uses real sine/cosine functions and checks twelve phases including quadrant axes and wraparound. The RTL itself contains no multipliers or trigonometric operators.

## Limits and Opus review

Review angle reduction, atan constants, Q formats, gain compensation, signed shifts, saturation, and valid latency. Accuracy is only checked at the included phases and ideal RTL simulation. There is no synthesis/timing proof, formal proof, physical implementation, or silicon measurement. A five-LSB test bound is a software acceptance threshold, not a universal accuracy guarantee.
