# Verification plan

- Compare plant, controller and poles with their equations, and margins with textbook loops.
- Raise the gain by exactly the gain margin: the loop must be at the edge of stability.
- Compare all peaks with a grid of 100,000 frequencies.
- Check that all 32 corner plants are used, and try the design on random plants.
- Require the example design to meet every requirement, and an impossible target to be reported.
- Compare the step response with a separate equation solver.
- Run the command line and read back its files.
- Break twenty-one rules one at a time; a test must fail for each.

These checks cover an assumed plant with two resonances. They establish no formal bound and no performance on real hardware.
