# Plant model and optimizer

## Weather and cooling

The profile contains hourly IT load, dry-bulb temperature, and relative humidity. Wet bulb uses the empirical Stull (2011) approximation at standard sea-level pressure, and its range is checked.

- **Heat.** The cooling load is IT power plus electrical losses near the racks (2%). The losses count as facility power too.
- **Towers.** Tower water is warmer than the wet bulb by an approach of `4.5 °C x heat / (rated heat x fan speed)`, between 1.5 and 12 °C. Fan power follows the cube of speed. The heat includes chiller and pump power, so each setting is balanced by repetition.
- **Outside air.** Water returns at 28 °C and is needed at 18 °C. The heat exchanger cools it to 2 °C above tower water. The share of the load that this covers needs no chiller.
- **Chillers** do the rest. Their efficiency is a fixed fraction of the ideal value between the refrigerant temperatures (3 °C below the supply water, and 8 °C above tower water), within limits, with a small part-load penalty. A running chiller keeps at least 15% load.

`PUE = (IT load + electrical losses + cooling power) / IT load`. Other building loads are left out.

## Planning

For each hour, every combination of tower cells, fan speed and chillers that can carry the load is listed. A dynamic program finds the path with the least cooling energy plus switching penalties. The tests compare it with trying every path. The summary compares the plan with choosing each hour alone, with one fixed tower setting, and with no outside-air cooling.

## Assumptions and limits

Plant ratings, approaches, efficiency and pump fractions are illustrative. The 48-hour profile is synthetic, and the plan knows it exactly. Water consumption, freezing, humidity control, water chemistry, degradation, chiller start-up, thermal storage, reliability, and actual controls are not modeled. Site-specific equipment curves are needed before using the method for facility decisions.
