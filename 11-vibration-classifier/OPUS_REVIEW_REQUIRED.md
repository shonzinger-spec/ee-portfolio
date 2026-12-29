# Review record

Status: **reviewed and corrected, 29 December 2026.** Reviewed by Claude, which also wrote the corrections. The corrections have not had a separate review.

## Findings

The original rules looked only at the dominant frequency and kurtosis. A healthy rotor with a tiny shaft-speed tone was called unbalanced, strong imbalance at another speed was called normal, a silent sensor was called normal, and bearing faults were found only near one resonance. The negative gate altered the output label rather than a rule. The rules now use known shaft speed, tone amplitude and an envelope spectrum, with an `unknown` result. Each mutant disables one rule.

## Remaining limits

Bearing faults are missed above a noise standard deviation of about 0.35 m/s². The original rules called about half of them correctly at 0.50 m/s², so the new rules are weaker there. Only one fault is reported per window.
