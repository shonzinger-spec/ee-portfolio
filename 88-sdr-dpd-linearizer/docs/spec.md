# Prompt 88 — scope

Create a reproducible baseband simulation of an OFDM transmitter driving a nonlinear memory-polynomial PA. Estimate an indirect-learning DPD inverse with complex least squares, accept coefficient updates only when the training ACLR objective improves, and evaluate the selected coefficients on an independently seeded held-out OFDM waveform. Report AM-AM/AM-PM behavior, adjacent-band leakage, EVM, PAPR, plots, and machine-readable traces.

## Boundaries

The PA is a synthetic model, not a fit to any physical part. The workflow has no RF upconversion, DAC/ADC quantization, feedback receiver errors, thermal/bias drift, channel, or hardware-in-the-loop behavior. ACLR masks are a transparent teaching metric, not a regulatory measurement configuration.
