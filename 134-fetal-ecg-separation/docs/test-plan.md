# Verification checklist

- FastICA recovers two known independent sources, and rank-deficient input is rejected.
- The filter passes the QRS band without delay and removes wander and high-frequency noise.
- The LMS filter removes reference leakage, and runs in the pipeline only when leakage is present.
- Peak detection and rate estimation are correct from 110 to 240 bpm. Each true beat is matched once.
- The clear scenario gives a correct rate and F1 above 0.95 on 20 random seeds that were not used for tuning.
- Records without a fetal signal never give a rate, on 40 random records.
- The noisier setting never gives a wrong rate.
- A missing maternal reference is reported.
- Replacing the simulated truth does not change the output or the rate.
- Break fifteen rules one at a time in an isolated copy and require a test to fail each time.

The results describe synthetic records only.
