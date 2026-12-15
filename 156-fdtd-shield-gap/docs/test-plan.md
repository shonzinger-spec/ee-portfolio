# Test plan

- Check the derived time step against the 2D free-space CFL limit and reject fractions above one.
- Verify the source lies in the cavity, PEC walls are placed correctly, and only the selected wall segment opens.
- Run deterministic finite-field cases and verify PEC cells remain zero.
- Compare open-gap and closed-wall simulations; the closed wall should suppress the outside-field maximum by at least 10x in the declared scenario.
- Run CLI and inspect CSV, JSON, and SVG outputs; all labels retain units and the 2D synthetic-model caveat.
- Run the isolated negative gate, which forces the gap closed and must cause aperture-focused tests to fail.
