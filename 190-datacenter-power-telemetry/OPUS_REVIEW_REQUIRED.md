# Independent Opus review required — Prompt 190

Status: implementation and local Icarus verification complete; **not yet independently reviewed**.

Please inspect and verify before treating the RTL as complete:

- Confirm the 32-monitor, six-channel ordering, signed sample interpretation, square width, accumulator width, mean-square shift, and integer-square-root result for full-scale -32768.
- Check the window boundary includes the final sample exactly once, `sample_valid` gaps do not advance the window, and outputs update atomically only at window completion.
- Review AXI-Lite AW/W independence, B/R hold behavior, address alignment/range checks, DECERR responses, WSTRB handling, and reset sequencing.
- Run `make test` and `make negative-gate`; inspect Icarus warnings and the intentional channel-index mutant rejection.
- Assess synthesis cost and combinational timing of the parallel integer-square-root network. Yosys and Verilator are unavailable here; no FPGA synthesis, timing closure, or board test is part of this result.
- Confirm documentation does not imply power/energy integration, calibration, revenue-meter accuracy, safety certification, or hardware validation.

Do not mark the review complete until independent review findings and any corrections are recorded.
