# 2D FDTD shielding-gap simulator

## In plain words

**How much of an electromagnetic disturbance escapes through a small opening?**

1. A simulated source excites a grid inside a conducting enclosure. One wall has a gap.
2. The solver updates the electric and magnetic fields in alternating steps, allowing the disturbance to travel through the grid and reach the opening.
3. Compare the arrival and magnitude at probes inside and outside. The same source without the box shows how much the box really shields. The field map shows why changing probe location can change the apparent shielding.

**[Open the interactive 3D view and traces ↗](https://shonzinger-spec.github.io/ee-portfolio/#156)** · [View the source data](output/)

Marker size follows field magnitude at each probe on separate scales. Gold indicates negative polarity.

[![Shield gap fields · Inside and Outside · Time (s)](../docs/motion/156.gif)](https://shonzinger-spec.github.io/ee-portfolio/#156)

**Reading the results**

Compare when the inside and outside probes first respond. Then inspect the field map for the spatial pattern around the gap. Probe location affects the reading, so one point cannot describe shielding performance throughout the enclosure.

In the example, the field at the far probe is 18 dB weaker than without the box. The gap matters, and so does the frequency:

| Gap | 800 MHz | 900 MHz | 1,000 MHz |
|---|---|---|---|
| 15 mm | 22 dB | 37 dB | 71 dB |
| 45 mm | 3 dB | 18 dB | 50 dB |
| 75 mm | −6 dB | 9 dB | 36 dB |
| 125 mm | −9 dB | 0 dB | 22 dB |

A negative value means that the box makes the field outside stronger: it resonates and the gap acts as an antenna.

## Implementation

This educational simulator models a z-polarized time-varying current inside a rectangular perfect-electric-conductor (PEC) enclosure with a single gap. It uses a two-dimensional TMz Yee-grid update in free space and a first-order Mur absorbing condition at the outer grid boundary. It runs until the field has settled, with and without the box, and writes amplitude maps, probe history, and a JSON summary with the shielding.

## Simulation output

![Near field](output/demo/near_field.png)

![Shielding study](output/demo/shielding_study.png)

## Run

```sh
python3 -m pip install -r requirements.txt
python3 -m pytest -q
python3 -m fdtd --config examples/demo.json --out output/demo
python3 -m fdtd --study        # also gaps and frequencies, about five minutes
bash tests/negative_gate.sh    # breaks 21 rules one at a time
```

The example source is synthetic. The plots are in dB, relative to the strongest field outside without the box; the CSV contains amplitudes in V/m.

## Scope and limits

This is a 2D, free-space, single-polarization screening model. It omits 3D fringing, finite wall conductivity, dielectric loss, seams/fasteners, cables, connector penetrations, material dispersion, calibration, and measured correlation. First-order Mur boundaries are approximate, especially for oblique incidence. Do not use these outputs for EMI/EMC certification, product sign-off, or prediction of a specific enclosure. See the [model notes](docs/model.md), [review record](OPUS_REVIEW_REQUIRED.md) and [verification log](docs/verification.log).
