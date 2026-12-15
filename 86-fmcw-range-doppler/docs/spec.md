# Prompt 86 — scope

Build a deterministic synthetic automotive FMCW radar demonstration with multiple targets, receiver noise, a two-dimensional range/Doppler FFT, peak extraction, and CSV/JSON/SVG outputs.

The sampled cube is the analytic complex dechirped IF signal, not ADC samples at the 77 GHz carrier. Each target is modeled by its ideal beat frequency from delay and a separate slow-time Doppler tone. This makes the range and velocity axes easy to verify while omitting range-Doppler coupling in the fast-time beat term.
