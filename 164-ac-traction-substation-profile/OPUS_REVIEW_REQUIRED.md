# Review record

Status: **reviewed and corrected, 31 December 2026.** Reviewed by Claude, which also wrote the corrections. The corrections have not had a separate review.

## Findings

The phase-pair currents, unbalance formula, transformer scaling and single-train solution are correct. Problems corrected:

- **Trains on the same substation ignored each other.** Each was solved as if alone, so two trains together saw too little voltage drop. They now share the substation transformer and the line they have in common. The largest drop in the original example went from 1.55% to 2.14%.
- **A train that reached the end of the line stayed there drawing or returning power.** It now leaves. In the example this affected freight C, which now starts at 20 km so that it stays on the line throughout; with that change the largest drop is 2.39%.
- **No voltage limits were checked.** Results now flag trains outside 19 to 27.5 kV.
- A load too large for the line gave an unclear error or none. The error now says so and gives the time.
- Missing settings were accepted.
- Ten of eleven planted faults passed the tests. The gate now catches nineteen.

## Remaining limits

Each train is fed only by its nearest substation, with no sharing between neighbors. Each train's power follows a timetable, whatever its voltage. When a train passes a midpoint it changes substation at once, with no neutral section. The unbalance in the example is small, at most 0.12%, because the assumed grid is strong. The results have not been compared with a railway load-flow program or measurements.
