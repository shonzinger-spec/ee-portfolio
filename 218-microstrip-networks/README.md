# Microstrip coupled-line and Wilkinson design sweeps

## In plain words

**How can a copper pattern split radio power or sample just part of it?**

1. The program starts from a target frequency and board material and searches for trace widths, gaps and lengths.
2. It calculates how much signal reaches each port across a band of frequencies for a directional coupler and a two-way divider.
3. Check the coupled fraction for the sampler. For the divider, compare both output levels and how effectively the outputs are isolated from each other.

**[Open the interactive 3D view and traces ↗](https://shonzinger-spec.github.io/ee-portfolio/#218)** · [View the source code](main.py)

The microstrip pair brightens with relative transmission and coupling across the frequency sweep.

[![Coupled lines and Wilkinson splitters · Through and Coupled · Frequency(GHz)](../docs/motion/218.gif)](https://shonzinger-spec.github.io/ee-portfolio/#218)

**Reading the results**

The preview compares the through and coupled ports of the directional coupler. Use the separate divider plot to compare its two outputs and their isolation. Each curve describes a different path between ports.

## Implementation

This Python tool searches initial dimensions for a symmetric microstrip directional coupler and a 3-port Wilkinson divider, then sweeps their modeled S parameters around a selected center frequency.

## Simulation output

![Network sweeps](artifacts/network_sweeps.svg)

## Run

```sh
python3 -m pip install -r requirements.txt
python3 -m pytest -q
python3 main.py --output-dir artifacts
```

The default is 2.4 GHz on a zero-thickness εr=3.48, 0.508 mm substrate. Outputs are two frequency-sweep CSV files, a JSON design summary, and an SVG comparison plot.

## Equations and model boundary

Single-line and symmetric coupled-line dimensions map to effective permittivity and even/odd impedances with Hammerstad-Jensen style closed-form fits. The coupled-line optimizer searches width, gap, and electrical length to approach a 10 dB coupling target while matching the modal system impedance to the 50 Ω port reference. The four-port coupler sweep then uses an ideal matched TEM coupled-line response with the geometry-derived coupling coefficient. This ideal network assumes equal even/odd phase velocity and perfect matching; its return loss, isolation, and directivity are therefore idealized and are explicitly unavailable in the summary rather than represented as realistic measurements.

The Wilkinson network is assembled as a 3-port nodal-admittance matrix with two lossless quarter-wave microstrip arms and a lumped isolation resistor. Its geometry search tunes arm width, electrical length, and resistor value around the familiar quarter-wave design.

References: Michael Steer, [microstrip line formulas](https://eng.libretexts.org/Bookshelves/Electrical_Engineering/Electronics/Microwave_and_RF_Design_II_-_Transmission_Lines_(Steer)/03%3A_Planar_Transmission_Lines/3.05%3A_Microstrip_Transmission_Lines) and [coupled microstrip even/odd-mode formulas](https://eng.libretexts.org/Bookshelves/Electrical_Engineering/Electronics/Microwave_and_RF_Design_II_-_Transmission_Lines_(Steer)/05%3A_Coupled_Lines_and_Applications/5.06%3A_Formulas_for_Impedance_of_Coupled_Microstrip_Lines); University of Kansas, [Analysis and Design of Coupled Line Couplers](https://ittc.ku.edu/~jstiles/723/handouts/Analysis%20and%20Design%20of%20Coupled%20Line%20Couplers.pdf).

## Limits

These closed-form models are for initial educational synthesis, not full-wave EM. Conductor and dielectric loss, dispersion, copper thickness/roughness, solder mask, bends, junctions, resistor parasitics, connectors, launch transitions, manufacturing tolerances, and electromagnetic coupling to the rest of a PCB are omitted. In particular, real microstrip even/odd phase-velocity mismatch limits coupler directivity, but the ideal TEM coupler S sweep omits that effect. No fabrication-ready dimension, measured performance, or product compliance is claimed.
