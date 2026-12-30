# Review record

Status: **reviewed and corrected, 29 December 2026.** Reviewed by Claude, which also wrote the corrections. The corrections have not had a separate review.

## Findings

The diode equation, bypass clamp, converter equations and both direction rules are correct. Input energy matches the load, losses and stored energy to within 0.1 %. Problems corrected:

- **The main result was not reported.** Under two of the three shaded patterns, both trackers settled on a lower peak, at 81 % and 57 % of the power available. The log gave only the last pattern, where they reach 99.7 %. All patterns are now reported.
- A tracker that scans for the highest peak now shows how the trap can be avoided.
- Open-circuit voltage was capped above 1,000 W/m². The published run does not go that high.
- No test measured tracking. The tests now cover it, and the negative gate catches ten mutants.
- An unused and incorrect `perturb_observe` function was removed.

## Remaining limits

The scan loses power while it sweeps. A pattern change that moves power by less than 10 % between samples does not start one, which leaves it 2 % below the highest peak in the last pattern. Gradual shading would be missed the same way; here the cloud changes instantly.
