# 2D indoor 6 GHz propagation grid

## In plain words

**Why might moving a wireless receiver a short distance change reception dramatically?**

1. The program places a transmitter, a second transmitter using the same channel and walls on a floor plan.
2. At each receiver location it adds direct, reflected and modeled edge paths with their phases. Paths arriving out of step can partly cancel.
3. Compare the signal map with the map that includes interference and noise. A strong signal can still share the channel with a strong competing transmitter.

**[Open the interactive 3D view and traces ↗](https://shonzinger-spec.github.io/ee-portfolio/#216)** · [View the source data](artifacts/coverage_grid.csv)

Height encodes received power across the indoor grid. Gold marks the selected row and sample.

[![Indoor propagation · Signal · x (m)](../docs/motion/216.gif)](https://shonzinger-spec.github.io/ee-portfolio/#216)

**Reading the results**

Choose a y position and follow signal strength across the room. Compare a dip with the floor plan and the path information in the coverage grid. The signal-to-interference-plus-noise column shows why a strong received signal alone does not guarantee a clean link.

## Implementation

This Python example estimates received power and SINR on a synthetic indoor floor plan with one serving AP, one co-channel interferer, and line-segment walls. It coherently adds a direct path, finite-wall single-bounce image-source reflections, and at most one strongest endpoint diffraction path when the direct path crosses a wall.

## Simulation output

![Indoor coverage](artifacts/indoor_coverage.svg)

## Run

```sh
python3 -m pip install -r requirements.txt
python3 -m pytest -q
python3 main.py --output-dir artifacts
```

Artifacts include a CSV receiver grid, JSON summary, and SVG maps of signal level and SINR. `--grid-m` and `--frequency-ghz` can be changed on the command line.

## Propagation assumptions

The free-space field magnitude is `λ/(4πr)` and each path uses a phase term `exp(-j 2πr/λ)`. Direct rays crossing walls receive the sum of configured insertion losses. Single-bounce reflections use mirrored-source geometry and a user-specified scalar reflection magnitude/phase. If a direct ray crosses a wall, the model evaluates paths via that wall’s endpoints, applies a single idealized knife-edge loss based on path excess, and adds the strongest edge contribution.

The knife-edge approximation follows the ITU-R P.526-16 single-edge expression for `J(v)` (equation 31); the implementation estimates `v = sqrt(2 Δr / λ)` from excess path `Δr`. This is an idealized 2D approximation, not a complete P.526 propagation procedure or an indoor-channel compliance result. [ITU-R P.526-16, Propagation by diffraction](https://www.itu.int/rec/R-REC-P.526-16-202511-I/en)

Thermal noise is estimated as -174 dBm/Hz plus the selected bandwidth and receiver noise figure. SINR is serving-link power divided by one modeled interferer plus thermal noise. The floor plan, insertion losses, reflection coefficients, AP powers, and user grid are illustrative synthetic inputs.

## Limits

No multi-bounce tracing, polarization, 3D ceiling/floor paths, measured dielectric properties, antenna pattern, fading statistics, traffic loading, or validated Wi-Fi 6E/7 channel model is included. Coherent summation can create very deep narrow synthetic cancellation nulls on this deterministic grid; those should not be read as measured site minima. The SVG is a qualitative comparative visualization, not a site-survey prediction or deployment guarantee.
