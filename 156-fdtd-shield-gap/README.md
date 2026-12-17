# 2D FDTD shielding-gap simulator (Prompt 156)

## In plain words

This model places a time-varying source inside a conducting enclosure and leaves a gap in one wall. It advances the electric and magnetic fields across a two-dimensional grid so the field leaking through the opening can be observed over time.

**[Open the interactive 3D view and traces ↗](https://shonzinger-spec.github.io/ee-portfolio/#156)** · [View the source data](output/)

Marker size follows field magnitude at each probe on separate scales. Gold indicates negative polarity.

[![Shield gap fields · Inside and Outside · Time (s)](../docs/motion/156.gif)](https://shonzinger-spec.github.io/ee-portfolio/#156)

**Reading the results**

Compare when the inside and outside probes first respond. Then inspect the field map for the spatial pattern around the gap. Probe location affects the reading, so one point cannot describe shielding performance throughout the enclosure.

## Implementation

This educational simulator models a z-polarized time-varying current inside a rectangular perfect-electric-conductor (PEC) enclosure with a single gap. It uses a two-dimensional TMz Yee-grid update in free space and a first-order Mur absorbing condition at the outer grid boundary. It writes a peak `|Ez|` envelope map, probe history, and a JSON run summary.

## Simulation output

![Near field](output/demo/near_field.svg)

## Run

```sh
python3 -m pip install -r requirements.txt
python3 -m pytest -q
python3 -m fdtd --config examples/demo.json --out output/demo
tests/negative_gate.sh
```

The example source is synthetic. The plot is normalized in dB to the largest field sample in the run; the CSV contains the simulated peak envelope in V/m. The gap-closed mutant is an internal numerical control, not evidence about a real enclosure.

## Scope and limits

This is a 2D, free-space, single-polarization screening model. It omits 3D fringing, finite wall conductivity, dielectric loss, seams/fasteners, cables, connector penetrations, material dispersion, calibration, and measured correlation. First-order Mur boundaries are approximate, especially for oblique incidence. Do not use these outputs for EMI/EMC certification, product sign-off, or prediction of a specific enclosure. Equations and limits are in [`docs/model.md`](docs/model.md).
