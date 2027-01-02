# Review record

Status: **reviewed and corrected, 2 January 2027.** Reviewed by Claude, which also wrote the corrections. The corrections have not had a separate review.

## Findings

The optimization itself was correct. Rewritten in a different form, it gives the same cost to the cent. Problems corrected:

- **The saving was not divided.** The schedule was $213 cheaper than charging at once, but $155 of that comes from choosing better hours. Feeding the grid adds only $58. Both are now shown.
- **The higher peak was not mentioned.** The cheapest schedule raises the highest grid power from 1,676 to 2,500 kW. A further case keeps the old peak. Then the saving is $108.
- **Half-hour steps did not work.** Arrival and departure hours were read as step numbers.
- The average charge included cars that had already left.
- An impossible request ended in a program crash instead of a message.
- Tests caught two of ten planted faults. The gate now catches twenty-one.

## Remaining limits

The fleet and the prices are invented. Cars arrive between midnight and 3 p.m. and none stays overnight, which is not how most people park. Prices and departures are known in advance. Battery wear is a fixed cost per kWh. At two cents per kWh, feeding the grid earns almost nothing; at three cents, nothing.
