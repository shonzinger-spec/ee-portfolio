# TMR model

## Logic

Each of three `pipeline_core` replicas has a three-register input delay and 16-bit running accumulator. A fault mask XORs selected accumulator bits on a clock edge. The top module computes bitwise majority:

`vote = (A & B) | (B & C) | (A & C)`.

That vote is fed back to all replica accumulators. After a single replica upset, the majority output stays correct on that cycle, and the next clock uses the voted state to recover the diverged register. This is a simplified cross-coupled TMR-with-scrubbing architecture, not a universal FPGA TMR implementation.

## Python harness

Python seeds the payload and independent Bernoulli upset generator. The default uses 48 cycles, seed 72026, and a 0.12 event probability per cycle. An event chooses one lane and one bit uniformly; this deliberately high probability makes short test runs exercise correction. It is not derived from particle flux, device cross section, altitude, shielding, or mission duration.

The reference accumulator is computed independently in Python. Icarus Verilog runs the generated testbench and emits each replica and voted state. A separate two-replica same-cycle fault case demonstrates the expected TMR limitation: majority protection guarantees correction only while a strict majority remains healthy.

## Limits

The input delay registers are not fault-injected; only the replicated accumulator state is. A Yosys iCE40 synthesis check confirms that the replicas are not merged; see the README. There is no place-and-route, timing closure, configuration-memory scrubbing, voter triplication, clock/reset fault analysis, correlated multi-bit upset model, or aerospace radiation qualification. The probability and fault pattern demonstrate logic behavior only and must not be presented as reliability or mission assurance evidence.
