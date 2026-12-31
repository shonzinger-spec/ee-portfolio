# Test plan

- Equal loads on AB/BC/CA in a balanced source should cancel negative-sequence voltage; a single phase-pair load should not.
- Pantograph voltage should decrease as power or path impedance grows; regenerative power may raise local voltage.
- Compare one train with the exact solution, and two trains side by side with one train of twice the power.
- Check that power from the grid equals train power plus all losses.
- Confirm that a train past the end of the line leaves it, and that voltage limits are flagged.
- Confirm moving trains change nearest-substation assignment and all profile arrays remain finite.
- Reject discontinuous schedule intervals and unsafe solver conditions.
- Run the 30 km example and inspect grid profile, per-train load CSV, summary and SVG.
- Break nineteen rules one at a time and confirm a test fails for each.
