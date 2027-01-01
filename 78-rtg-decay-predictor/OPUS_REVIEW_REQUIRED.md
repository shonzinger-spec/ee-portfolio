# Review record

Status: **reviewed and corrected, 1 January 2027.** Reviewed by Claude, which also wrote the corrections. The corrections have not had a separate review.

## Findings

The number of atoms, radioactivity, decay and matched-load formula are correct. Problems corrected:

- **The explanation did not match the model.** The README said that electricity falls faster than heat because the temperature difference shrinks. In the model only the assumed aging did that; without aging, electricity fell more slowly than heat.
- **The cause was the temperature rule.** It made the temperature difference follow the square root of the heat. The model now balances heat: what the fuel gives equals what leaks through the thermocouples plus what the current carries away. The temperature difference then falls almost in step with the heat, and output falls roughly with its square. After 50 years, 45% of the electrical power remains, not 61%. Without aging it is 51%, against 67% of the heat.
- **Heat and radioactivity could disagree.** Changing the half-life changed one and not the other. Heat is now calculated from the decays, which gives 0.568 W per gram, close to the 0.56 used before.
- **Impossible converters were accepted,** such as 98% efficiency where physics allows at most 77%. They are now refused.
- The Seebeck curve started at 98.4% instead of 100%.
- Missing settings, a negative cold-side temperature and parts that improve with age were accepted.
- Seven of ten planted faults passed the tests. The gate now catches twenty.

## Remaining limits

Thermocouple properties and aging rates are invented, and have not been compared with a real generator. The cold side stays at 180 K. That is very cold: radiating this much heat at 180 K would take about 42 m² of radiator. Real generators run their cold side much hotter. Heat that bypasses the thermocouples is not separated from heat that leaks through them. The fuel is pure plutonium-238, without the oxide or other isotopes.
