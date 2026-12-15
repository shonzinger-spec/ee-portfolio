# Model and safety boundary

Each channel is a 12-bit unsigned code from 0 through 4095, linearly scaled to a synthetic 0–250 bar range. In the demonstration, the 1oo2 trip vote is `channel_A >= high_trip OR channel_B >= high_trip`; either single high channel requests a trip. An out-of-range code, detected ADC bit fault, or disagreement larger than the configured tolerance for the configured number of consecutive samples also requests a trip. The trip output latches. A manual reset is accepted only when both codes are valid, both decoded pressures are below a separate reset threshold, they agree within tolerance, and no startup diagnostic fault remains.

Disagreement persistence is measured in samples, not wall-clock time. Pressure sensor drift is represented with synthetic per-sample offsets. The stuck-at-bit example models an ADC built-in test that drives all-zero and all-one diagnostic patterns and compares the returned bit. This is a simplified fault-injection model; it does not establish that a particular sensor, ADC, or safety controller can perform such a test in service.

The project is not a Safety Instrumented Function and does not implement or claim IEC 61511/61508 compliance, a Safety Integrity Level, diagnostic coverage, probability of failure on demand, proof-test interval, common-cause failure analysis, or safe-state behavior for any actual plant. It omits process dynamics and hazard analysis, sensor independence, wiring, input modules, logic solver, outputs/final elements, diagnostics coverage, timing, environmental qualification, cybersecurity, operator procedures, lifecycle management, and validation. The deterministic sample patterns are educational only. No device or industrial process is connected or controlled.

References:

- [IEC 61511-1 overview from the IEC Webstore](https://webstore.iec.ch/en/publication/24241): standard scope includes specification, design, installation, operation, and maintenance of process-sector SISs.
- [UK HSE functional-safety guidance](https://www.hse.gov.uk/eci/functional.htm): describes functional-safety assessment and the role of BS EN 61511.
- [NIOSH, Programmable Electronic Mining Systems best-practice recommendations, voting architecture discussion](https://www.cdc.gov/niosh/media/pdfs/2026/03/2005-150.pdf#page=39): explains voting architectures and tradeoffs; this simulator does not model those reliability calculations.
