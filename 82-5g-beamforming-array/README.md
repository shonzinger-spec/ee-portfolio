# 5G 64-Element Beamforming Phase Array Math

## In plain words

**How can an antenna point its beam without physically turning?**

1. The model places antennas half a wavelength apart. It shifts the phase of each transmitted wave so the waves arrive in step in the chosen direction.
2. It rounds each phase to an available hardware setting and adds the waves at every viewing angle. The sum gives the shape of the beam.
3. Steer to 45 degrees, then reduce the element count. Compare the direction and width of the strongest peak to separate steering from directivity.

**[Open the interactive 3D view and traces ↗](https://shonzinger-spec.github.io/ee-portfolio/#82)** · [View the source data](output/principal_plane.csv)

The array carries the selected number of elements. The curve shows the simulated angle cut above −45 dB. Gold follows the cursor.

[![Phased array beam pattern · Array factor · Angle(°)](../docs/motion/82.gif)](https://shonzinger-spec.github.io/ee-portfolio/#82)

**Reading the results**

Move the steering angle and watch the strongest peak follow it. Then reduce the element count at a fixed angle. The width of the main peak shows how sharply the modeled array distinguishes neighboring directions: 2.2° with 64 elements, and about twice that with 32.

The command line also shows two ways to spoil the beam. `--spacing-wavelengths 0.6` creates a second, equally strong beam at −74°. `--phase-bits 1` creates one at −45°. The program warns about both.

## Implementation

**(simulated, open source)** A dependency-free Python model computes phase commands for a uniform linear array, 64 elements by default, and evaluates its idealized array factor. The default case uses 28 GHz, half-wavelength spacing, a 45-degree scan, and a 9-bit phase quantizer. It emits per-element phases and equivalent relative-delay values, a principal-plane sweep, a JSON summary, and 2D/3D SVG radiation-pattern visualizations.

The model is narrowband and uses isotropic elements, uniform amplitude, and free-space phase. It excludes element radiation patterns, mutual coupling, RF feed losses, calibration, propagation, hardware behavior, and 5G protocol/regulatory qualification. The equivalent relative delays are informational; the simulated controls are quantized phase shifts.

## Simulation output

![Pattern 2d](output/pattern_2d.svg)

![Pattern 3d](output/pattern_3d.svg)

## Run

```sh
python3 -m arraybeam --output output
python3 -m pytest -q
bash tests/negative_gate.sh
```

Other options are `--elements`, `--angle-deg`, `--frequency-ghz`, `--spacing-wavelengths`, `--phase-bits` and `--step-deg`. The negative gate breaks twenty rules one at a time and requires a test to fail for each.

See the [model notes](docs/model.md), [review record](OPUS_REVIEW_REQUIRED.md) and [verification log](docs/verification.log).
