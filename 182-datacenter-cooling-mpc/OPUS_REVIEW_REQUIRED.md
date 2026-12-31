# Review record

Status: **reviewed and corrected, 31 December 2026.** Reviewed by Claude, which also wrote the corrections. The corrections have not had a separate review.

## Findings

The rack temperature step, fan and chiller formulas, energy totals and PUE are correct. Problems corrected:

- **Looking ahead was presented as the source of the saving.** It is not. One fixed setting (10 °C water, fan at 65%) gives 88% of it. The results now include that setting. Planning 1, 2, 4, 8 or 12 steps ahead changes energy use by less than 0.1%.
- **The controller was given the future exactly,** including the random part. It now gets only the schedule and corrects it with the last measured demand.
- **A small surprise overheated the racks.** With demand 25% above the forecast, the old controller broke the limit in 20 steps of the day. The new one does so in one step.
- **Fan heat was left out of the cooling load.** Fans now add their own heat.
- The plan held one setting for the whole horizon, so it could not plan a change. It now allows one.
- If no plan was safe, the fallback depended on the order of the settings list. It is now always the coldest water and fastest fan.
- Missing settings were accepted.
- All twelve planted faults passed the tests. The gate now catches nineteen.

## Remaining limits

The best fixed setting is chosen with hindsight, for this one day. The controller's extra saving over it is about 620 kWh, or 0.9%, and was 606 to 656 kWh with other random seeds. The controller plans with the same model that it is tested on. The racks have no stored cooling and respond within minutes, which is why looking ahead gains nothing here. It changes setting 48 times in the day, including swings between 8 and 16 °C water at night, which real equipment might not follow. Every number comes from an invented data center.
