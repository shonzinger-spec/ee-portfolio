# Acceptance checks

- Slope compensation is calculated in current and comparator-voltage units and meets the subharmonic threshold above half duty.
- Below half duty, the modeled minimum slope compensation is zero.
- State-space matrices have consistent dimensions and stable passive power-stage poles.
- Open/closed loop responses are finite, crossover is below switching frequency, and selected phase margin clears the project gate.
- Small reference step settles to its target without numerical instability.
- Reversed slope-compensation criterion is rejected by the isolated mutant.
- Documented run creates the loop plot and logs; independent Opus review remains pending.
