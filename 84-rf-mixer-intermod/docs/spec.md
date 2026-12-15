# Prompt 84 — scope

Create a Python diagnostic planner for a memoryless nonlinear RF mixer. Expand a two-tone RF and local-oscillator input through polynomial terms up to seventh order; combine frequency products; calculate their idealized voltage amplitudes from the configured polynomial coefficients; flag frequency lines inside a user-defined IF band; identify the desired difference-frequency line; and export a product table, summary, and spectrum plot.

## Boundaries

This is an analytic two-cosine polynomial demonstration. It has no fitted transistor model, LO pumping/switching model, device memory, impedance matching, conversion-loss model, filters, noise, compression calibration, or measured mixer data. Default coefficients are illustrative. In-band classification is purely a frequency comparison; it does not mean a product survives a real IF filter or exceeds a receiver's noise floor.
