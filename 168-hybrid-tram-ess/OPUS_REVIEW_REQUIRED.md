# Review record

Status: **reviewed and corrected, 2 January 2027.** Reviewed by Claude, which also wrote the corrections. The corrections have not had a separate review.

## Findings

The energy and loss calculations were correct. Problems corrected:

- **The main result depended on the time step.** The battery peak was 180 kW with 1 s steps but 250 kW, no better than without a capacitor, with 0.5 s or 0.1 s. The capacitor ran empty, and only the coarse step hid it. Filter and refill speed are now set so that it does not run empty. The peak is 180 kW at every step.
- **The battery went on supplying power while braking energy was thrown away,** for six seconds of the trip. This can no longer happen.
- **The comparison was unfair.** The tram with only a battery left 0.93 kWh of driving demand unserved and lost 2.32 kWh of braking energy. Neither was reported. Both are now shown.
- The claim of 25 % less battery use is gone. See below.
- Tests caught five of nine planted faults. The gate now catches twenty-one.

**What the comparison shows:** the capacitor lowers the battery peak by 28 %, serves the whole demand and recovers all braking energy. It does not reduce the energy that flows through the battery. That is about 5 % higher, because the tram now gets everything it asks for. For each kWh of driving it is 20 % lower.

## Remaining limits

The trip, both stores and their efficiencies are invented. No voltages, converters, temperature or aging are modeled, so nothing follows about battery life. The sizes were chosen for this one trip.
