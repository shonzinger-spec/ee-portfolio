# Memory-polynomial PA and indirect-learning DPD

The complex baseband PA model is `y[n] = sum(p in {1,3,5}) sum(m=0..M-1) a[p,m] x[n-m] |x[n-m]|^(p-1)`. The complex coefficients create both AM-AM and AM-PM behavior and memory taps. They are chosen for an illustrative compression/regrowth exercise; they were not fitted to a device.

Seeded QPSK data occupy symmetric subcarriers around DC in a 256-point OFDM waveform with a cyclic prefix. One seeded waveform is used to estimate coefficients. A second seed creates a separate held-out validation waveform. The indirect-learning method fits a postdistorter `P(y) ≈ x` from training input/output captures using a regularized complex least-squares solve over a memory-polynomial basis, then applies those coefficients to the baseband input as a predistorter. The update loop accepts a candidate only when the training adjacent/channel power objective decreases; a rejected update ends adaptation. Validation data are not used to fit or select coefficients.

The reported leakage metric is `10 log10(P_adjacent / P_main)` in dB. More negative values mean less adjacent-band power. For the default educational masks, the occupied edge is at 30 subcarrier bins from DC in the normalized 256-point spectrum, and each immediately adjacent measurement band spans the next 30 bins, matching the occupied-channel bandwidth on each side. The worst of the lower and upper adjacent ratios is reported. EVM is RMS error after fitting one complex scalar gain to the validation output. PAPR is peak-to-average input/output power ratio. The same validation samples and frequency masks are used before and after DPD.

DPD reduces adjacent energy by increasing and reshaping the drive waveform. The default result has higher output PAPR after predistortion; this implies additional peak headroom would be needed in a real implementation. The simulation has no clipping or backed-off transmitter model, so its ACLR result cannot be read as an efficiency or hardware guarantee.

## References

- Analog Devices, [Digital Predistortion for RF Communications: From Equations to Implementation](https://www.analog.com/en/resources/analog-dialogue/articles/digital-predistortion-for-rf-communication.html), discusses memory-polynomial DPD and least-squares coefficient estimation.
- Analog Devices, [How to Make a Digital Predistortion Solution Practical and Relevant](https://www.analog.com/en/resources/analog-dialogue/articles/how-to-make-a-digital-predistortion-solution-practical-and-relevant.html), discusses practical DPD measurement and implementation considerations.
