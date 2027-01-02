# Prompt 104 implementation specification

Build a Python/networkx educational model for clock distribution over a multi-millimeter virtual die. It generates a balanced rectilinear sink tree, estimates segment resistance and capacitance, calculates Elmore delay at every sink, and searches configured clock-buffer choices across internal levels. It must explicitly state whether the requested skew target is satisfied and expose the bounded nature of the search.

## Acceptance checklist

- [x] Deterministic rooted tree covers every configured sink exactly once.
- [x] Segment wire resistance/capacitance and sink loads contribute to delays.
- [x] Analytic single-wire case validates downstream capacitance and half-wire self-capacitance.
- [x] Candidate buffer search is bounded and reports its explored candidate count.
- [x] Target outcome and worst/earliest delays are reported without asserting success when unmet.
- [x] Document approximations and unavailable production CTS/STA validations.
- [x] Delays match a separate circuit calculation, with and without buffers.
- [x] The balanced tree reaches every sink at the same time for 60 random designs.
- [x] Skew is also reported for chips whose parts vary.
- [ ] Compare against a trusted CTS/STA output on a matched topology before any signoff claim.
