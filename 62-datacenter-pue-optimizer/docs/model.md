# Plant model and optimizer

## Weather and cooling

The profile contains hourly IT load, dry-bulb temperature, and relative humidity. Wet bulb is computed with the empirical Stull (2011) approximation at standard sea-level pressure. The approximation is range checked, but no pressure correction or psychrometric state solver is included.

The cooling load is IT power plus a configurable internal heat fraction. The tower approach varies with fan speed; economizer capacity is a UA approximation based on the chilled-water supply target, wet bulb, tower approach, and heat-exchanger approach. Any residual cooling load is served by staged chillers. Chiller COP uses a clipped Carnot-fraction estimate with a part-load factor. Tower heat rejection includes cooling load, chiller work, and estimated pump heat; candidate tower states must meet heat-rejection capacity.

Facility cooling power sums chiller compressors, tower fans, chilled/condenser pumps, and economizer pumps. `PUE = (IT load + modeled cooling power) / IT load`; electrical distribution losses and other facility loads are omitted. A dynamic program chooses an hourly path minimizing cooling energy plus explicit chiller/tower/speed switching penalties across the supplied forecast. It is a planning model, not a real-time controller or a plant digital twin.

## Assumptions and limits

Plant ratings, UA, approaches, COP curve, pump fractions, and fan power are illustrative defaults. The bundled 48-hour IT and weather profile is synthetic. The optimizer only compares feasible states from its discretized tower-speed set. Water consumption, humidity control, water chemistry, equipment degradation, chiller sequencing transients, thermal storage, reliability, and actual controls are not modeled. Site-specific calibrated equipment curves and constraints are needed before using the method for facility decisions.
