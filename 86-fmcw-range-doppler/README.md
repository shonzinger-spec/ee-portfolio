# Automated Radar FMCW 2D FFT Pipeline

## In plain words

**How can radar tell how far away two objects are and how fast they move?**

1. The radar sends repeated frequency sweeps. Each target returns a delayed copy whose phase changes as the target moves.
2. Mixing the return with the transmitted sweep produces a beat frequency. The processor uses variation within a sweep for distance and between sweeps for motion.
3. Move the first target while leaving the second at 52 m. The live trace shows one sweep, while the full range and velocity map uses many.

**[Open the interactive 3D view and traces ↗](https://shonzinger-spec.github.io/ee-portfolio/#86)** · [View the source code](fmcw/model.py)

Targets sit at the selected range and 52 m. The pulse animation illustrates the paths at a slowed, illustrative speed.

[![FMCW radar · In phase and Quadrature · Time (µs)](../docs/motion/86.gif)](https://shonzinger-spec.github.io/ee-portfolio/#86)

**Reading the results**

Move the first target while the second stays at 52 m. The live view shows one noise-free chirp. The full range–Doppler map below uses a sequence of chirps to separate the two targets in both distance and velocity.

## Implementation

**(simulated, open source)** A dependency-free Python demonstration generates a noisy complex IF cube for two moving targets, applies Hann windows and sequential range/Doppler radix-2 FFTs, finds peaks that stand out from the noise, and writes a full matrix CSV, detection CSV, IF preview, JSON summary, and SVG heatmap.

The default simulated detections are evidence for this synthetic model only. It uses a 77 GHz carrier, 500 MHz sweep, 40 µs chirp, 12.8 MHz IF sample rate, 128 chirps, seeded noise, and two configured targets; exact output measurements are in `docs/verification.log`.

The code does not sample the 77 GHz RF carrier. It synthesizes dechirped IF beat signals directly, keeps Doppler separate from fast-time beat, and assumes equal noise everywhere when it sets the detection threshold. It is not a validated automotive radar, range-Doppler coupling model, or safety system.

## Simulation output

**Recreate the plot** · Install the project dependencies and Matplotlib, then run `PYTHONPATH=. python3 scripts/plot_results.py` from this folder.

![Range doppler](docs/img/range_doppler.png)

## Run

```sh
python3 -m fmcw --output output
python3 -m pytest -q
bash tests/negative_gate.sh
```

Try other targets, each as distance, closing speed and echo strength:

```sh
python3 -m fmcw --targets-json '[[10,0,1],[60,5,0.01]]'   # a faint object behind a strong one
python3 -m fmcw --targets-json '[[25,30,0.7]]'            # too fast: shown at the wrong speed
python3 -m fmcw --targets-json '[]'                       # an empty road: no detections
```

The negative gate breaks twenty rules one at a time and requires a test to fail for each.

See the [model notes](docs/model.md), [review record](OPUS_REVIEW_REQUIRED.md) and [verification log](docs/verification.log).
