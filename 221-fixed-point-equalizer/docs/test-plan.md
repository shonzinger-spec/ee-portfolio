# Acceptance checklist

- [x] C11 build is warning-clean with `-Wall -Wextra -Werror -pedantic`.
- [x] C DSP source and C host tests contain no `float` or `double` types or math-library calls.
- [x] Integer CORDIC returns Q1.15 sine/cosine values and passes cardinal-point tests.
- [x] Bass, mid, and treble sections are designed and quantized to Q3.13.
- [x] Zero-gain cascade is checked against exact input samples.
- [x] Boost/cut, out-of-band, saturation, invalid input, transactional init, and 36 extreme design requests are tested; 30 extreme requests are accepted and six are safely rejected after Q3.13 range/stability checks.
- [x] Deterministic tone sweep emits CSV and a plotting script produces a response graph.
- [x] Documentation states design equations, quantization limits, evidence, and unverified claims.
- [x] Opus review is explicitly requested and remains pending.
