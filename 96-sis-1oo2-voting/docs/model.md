# Model and safety boundary

Each channel is a 4–20 mA transmitter spanning 0–250 bar, read by a 12-bit converter that spans 0–24 mA, so one code is about 0.09 bar. A current at or below 3.6 mA or at or above 21 mA is a loop fault, following the common NAMUR NE 43 convention. In the demonstration, the 1oo2 trip vote is `channel_A >= high_trip OR channel_B >= high_trip`.

The trip output is also requested by a loop fault, an impossible code, an ADC self-test fault, or disagreement larger than the tolerance in at least 3 of the last 10 samples. Counting within a window means that occasional agreement does not hide a fault that comes and goes.

The logic powers up tripped and the trip latches. `reset` is called every sample. It clears the trip only on a new press (released, then pressed) while both loops are healthy, both pressures are below a separate reset threshold, they agree within tolerance, and no self-test fault remains. A press that is refused must be released and repeated. The simulation makes one release and press before the first sample.

Disagreement is measured in samples, not wall-clock time. Sensor drift is represented with synthetic per-sample offsets. The self-test drives all-zero and all-one patterns through the converter model and compares every returned bit. It runs only at startup; a bit that sticks later is found only if it makes the channels disagree. Two sensors that fail together at the same plausible pressure are not detected.

The project is not a Safety Instrumented Function and does not implement or claim IEC 61511/61508 compliance, a Safety Integrity Level, diagnostic coverage, probability of failure on demand, proof-test interval, common-cause failure analysis, or safe-state behavior for any actual plant. It omits process dynamics and hazard analysis, sensor independence, wiring, input modules, logic solver, outputs/final elements, diagnostics coverage, timing, environmental qualification, cybersecurity, operator procedures, lifecycle management, and validation. The deterministic sample patterns are educational only. No device or industrial process is connected or controlled.

References:

- [IEC 61511-1 overview from the IEC Webstore](https://webstore.iec.ch/en/publication/24241): standard scope includes specification, design, installation, operation, and maintenance of process-sector SISs.
- [UK HSE functional-safety guidance](https://www.hse.gov.uk/eci/functional.htm): describes functional-safety assessment and the role of BS EN 61511.
- [NIOSH, Programmable Electronic Mining Systems best-practice recommendations, voting architecture discussion](https://www.cdc.gov/niosh/media/pdfs/2026/03/2005-150.pdf#page=39): explains voting architectures and tradeoffs; this simulator does not model those reliability calculations.
