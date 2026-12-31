# Acceptance checks

- Wave speed, impedance, attenuation and launched current match hand calculation.
- Echoes arrive after the path lengths say and with the expected size and sign.
- 200 records at five positions: typical error below 30 m, none above 100 m.
- Noise, silence and very weak faults are reported as not located.
- A larger later pulse of either sign does not change the answer.
- Clock and wave-speed errors move the answer by the calculated amount.
- Arrival timing on a clean pulse is within 5 ns.
- Short records, positions off the line and invalid settings are refused.
- `tests/negative_gate.sh` breaks eighteen rules one at a time; a test must fail for each.
