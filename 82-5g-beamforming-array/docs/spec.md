# Prompt 82 — scope

Build a Python model of a 64-element uniform linear phased array. Given carrier frequency, steering angle, element spacing, and phase-shifter resolution, compute each element's centered position, continuous phase command, quantized phase command, phase error, and equivalent relative geometric time delay. Evaluate the normalized array factor across the principal plane and render two-dimensional and three-dimensional spatial pattern plots.

## Scope boundaries

The array is ideal, narrowband, uniformly excited, and uses isotropic elements in free space. The spatial pattern is array factor only. Mutual coupling, element patterns, feed network losses, calibration errors, polarization, materials, propagation, regulatory limits, beamforming protocols, and hardware are not modeled. The displayed equivalent time delay is a geometric phase-equivalent reference; the implementation commands quantized phase shifters. This is not a 5G compliance or antenna-performance claim.
