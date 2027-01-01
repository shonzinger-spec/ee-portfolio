# Review record

Status: **reviewed and corrected, 1 January 2027.** Reviewed by Claude, which also wrote the corrections. The corrections have not had a separate review.

## Findings

The wet-bulb formula, the planning method and the energy totals are correct. Problems corrected:

- **Outside air was credited with too little.** It was used only when it could cool the water all the way to 18 °C. Cooling the warm 28 °C return water part of the way was ignored, and the return temperature had no effect. At 12 °C wet bulb the old model found no free cooling; outside air can now carry the whole load there.
- **Towers lost capacity with the cube of fan speed.** Capacity now follows airflow, which is proportional to speed. Tower water also gets warmer as the towers carry more heat.
- **Chillers were modeled as making 6 °C refrigerant for 18 °C water,** which overstated their power. The refrigerant is now 3 °C below the water.
- **Chillers could run almost empty.** They now keep their smallest stable load.
- **Electrical losses made heat but used no power.** They now count in facility power and PUE.
- **The value of planning was not shown.** The results now compare the plan with simpler ways to run the plant. Looking ahead saves about 6 kWh in two days, including switching penalties.
- Missing and negative settings were accepted; one gave negative energy use.
- All ten planted faults passed the tests. The gate now catches twenty-two.

Cooling energy in the example fell from 8,035 to 2,110 kWh, and average PUE from 1.19 to 1.07, because the plant model changed. It is not an improvement in any real plant.

## Remaining limits

The plant, weather and equipment curves are invented. The large benefit of outside air depends on the warm 18/28 °C water. Tower approach is taken as proportional to heat per unit of airflow, and does not change with weather. Water use, freezing, humidity control, heat storage, equipment wear and other building loads are left out. The forecast is assumed to be exact.
