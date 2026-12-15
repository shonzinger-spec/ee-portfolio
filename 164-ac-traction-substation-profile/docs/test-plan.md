# Test plan

- Equal loads on AB/BC/CA in a balanced source should cancel negative-sequence voltage; a single phase-pair load should not.
- Pantograph voltage should decrease as power or path impedance grows; regenerative power may raise local voltage.
- Confirm moving trains change nearest-substation assignment and all profile arrays remain finite.
- Reject discontinuous schedule intervals and unsafe solver conditions.
- Run the 30 km example and inspect grid profile, per-train load CSV, summary and SVG.
- Run the phase-pair mapping mutant and confirm balance tests fail.
