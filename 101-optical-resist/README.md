# Projection lithography and resist threshold

## In plain words

**Which mask features survive a finite lens aperture?**

1. Draw four narrow openings on a 10 nm raster and illuminate them from five angles.
2. Clip each shifted spectrum to a circular pupil at 193 nm and average intensities before applying a resist threshold.
3. Scrub across the central cut to see when neighboring lines merge. At NA 0.55 the intensity never crossed the threshold, so no lines printed.

**[Explore the 3D model ↗](https://shonzinger.com/lab/#101)** · [Run data](../docs/data/101.json)

[![Projection lithography and resist threshold](../docs/motion/101.gif)](https://shonzinger.com/lab/#101)

The gold resist remains above threshold. The pointer follows the wafer cut, extruded across the line length.

## Reading the experiment

The horizontal axis is wafer position (nm). The plotted series are Intensity, Developed (relative). Change the scenario to compare runs at the same position. The table uses the full calculation before display sampling.

| Scenario | printed width nm | segments |
| --- | ---: | ---: |
| NA 0.85 | 420 | 4 |
| NA 0.55 | 0 | 0 |
| NA 1.2 | 380 | 4 |

## Reproduce and check

Run these commands from this directory in a Python 3.13 virtual environment.

```sh
python3 -m pip install -r requirements.txt
python3 study.py > run.json
```

[The calculation](study.py) uses a fixed seed where randomness is involved. The script checks the numerical conditions below before exporting the curves. A failed assertion stops the run.

- `intensity.sum()<=mask.sum()+1e-6`

## Scope

Scalar optics and a hard threshold omit resist chemistry and aberrations. This is an educational model for study 101.
