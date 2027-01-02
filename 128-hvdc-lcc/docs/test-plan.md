# Verification checklist

- Sequence voltages match hand calculations. Average voltage and ripple match the waveform of an ideal bridge.
- The simulation starts in balance and stays there without a disturbance.
- A moderate disturbance is ridden through at full power. A strong one hands current control to the receiving end, at the values calculated by hand.
- Power recovers after the disturbance, and just as fast after a long one.
- Current limits work, including the lower one at low voltage. Power beyond the link's ability is refused.
- The line current follows its equation, and smaller time steps change little.
- Twelve firing events per cycle, evenly spaced.
- Twenty-one rules are broken one at a time; a test must fail for each.

These checks concern this average model only.
