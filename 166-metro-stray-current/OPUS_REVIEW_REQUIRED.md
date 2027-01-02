# Review record

Status: **reviewed and corrected, 2 January 2027.** Reviewed by Claude, which also wrote the corrections. The corrections have not had a separate review.

## Findings

The voltage along the rail was solved correctly for the network that was described. The network was the problem. Corrected:

- **The leaked current depended on the grid.** Leakage was set per grid point, so more points meant more leakage: 1.8, 3.4, 6.4 and 12 A for 21, 41, 81 and 161 points. It is now set per kilometer, and the result stays the same within 1 %.
- **Substations took their current from the ground.** Each rail end was tied to distant earth, so current that had leaked out never had to come back. Real running rails are kept apart from earth. The substations now take out of the rail exactly what the trains put in. Current leaks out between the trains and returns near the substations, which is the pattern stray current is known for.
- **Trains jumped from grid point to grid point.** Their current is now shared between the two nearest points.
- The same substation could be entered twice.
- Tests caught two of nine planted faults. The gate now catches twenty-two.

**The answer changes a lot:** about 0.10 A leaks at most, not several amperes.

## Remaining limits

All resistances are invented but of a realistic size. Both steel groups carry the same current, because the model is the same on both sides. The soil is one thin even sheet. Braking trains feed current back to the substations, which needs substations that can accept it. Nothing was compared with a measured track, and the result says nothing about actual corrosion.
