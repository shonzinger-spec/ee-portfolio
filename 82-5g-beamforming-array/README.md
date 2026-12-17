# 5G 64-Element Beamforming Phase Array Math (Prompt 82)

**[Adjust the model in Signal Lab ↗](https://shonzinger-spec.github.io/ee-portfolio/#82)**

[![Phased array beam pattern · Array factor · Angle(°)](../docs/motion/82.gif)](https://shonzinger-spec.github.io/ee-portfolio/#82)

**(simulated, open source)** A dependency-free Python model computes phase commands for a 64-element uniform linear array and evaluates its idealized array factor. The default case uses 28 GHz, half-wavelength spacing, a 45-degree scan, and a 9-bit phase quantizer. It emits per-element phases and equivalent relative-delay values, a principal-plane sweep, a JSON summary, and 2D/3D SVG radiation-pattern visualizations.

The model is narrowband and uses isotropic elements, uniform amplitude, and free-space phase. It excludes element radiation patterns, mutual coupling, RF feed losses, calibration, propagation, hardware behavior, and 5G protocol/regulatory qualification. The equivalent relative delays are informational; the simulated controls are quantized phase shifts.

## Simulation output

![Pattern 2d](output/pattern_2d.svg)

![Pattern 3d](output/pattern_3d.svg)

## Run

```sh
python3 -m arraybeam --output output
python3 -m pytest -q
```

See [model and references](docs/model.md), [verification evidence](docs/verification.log), and [Opus review checklist](OPUS_REVIEW_REQUIRED.md).
