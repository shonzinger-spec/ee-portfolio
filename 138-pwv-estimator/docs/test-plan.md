# Verification checklist

- Cubic interpolation finds a known crossing on a curve more closely than a straight line; invalid requests are refused.
- The filter uses no later samples. The beat period is measured on known pulse trains, and noise or a flat line gives none.
- The foot of an ideal pulse is found at its 10% point, with and without a spike in front of it.
- A missing beat at either site loses only that beat.
- 30 low-noise and 30 noisy records stay within their error limits. These seeds were not used to choose the method.
- Rates from 30 to 150 beats per minute, delays from 0.02 to 0.5 s and sample rates from 200 to 2000 Hz work.
- Noise, a flat line or two different heart rates give no result. Unsupported settings are refused.
- Bias, RMSE and velocity match their definitions. The command writes consistent files.
- `tests/negative_gate.sh` breaks eighteen rules one at a time; a test must fail for each.

These criteria test synthetic records only, not clinical accuracy.
