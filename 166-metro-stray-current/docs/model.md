# Model description

| Part | Value in the example |
|---|---|
| Both running rails together | 0.025 Ω per km |
| Rails to trackbed steel | 7.5 Ω for one km of track |
| Each of two steel groups | 0.01 Ω per km |
| Each steel group to the soil | 0.2 Ω for one km |
| Soil | 100 Ω·m, 10 m wide, 2 m deep |
| Soil to distant earth | 45,000 Ω for one m² |
| Ground rods on the steel, at each substation | 1.5 Ω each |

The track is divided into equal pieces. Every point stands for the track around it, and the two end points for half as much. That makes the result independent of the number of points.

A driving train puts its current into the rails; a braking train takes it out. A train between two substations is fed by both, the nearer one giving more, in proportion to distance. Outside them, the last one feeds it alone. Each substation takes the same current out of the rails. The rails have no connection to earth of their own, so what leaks out somewhere returns somewhere else.

The network does not change while the trains move. It is factorized once and solved for all times.

`stray_current_a` is the sum of all current leaving the rails. `steel_charge.csv` adds up the current leaving the steel into the soil over time; current flowing back in does not reduce it.

## Limits

No rail joints, insulation faults, parallel tracks, voltage limiters, pipes or coatings are included. Voltage drop in the overhead line does not change how substations share the load. Chemistry at the steel surface is left out, so charge cannot be turned into lost metal. Real work needs measured resistances and the standard itself.
