# Data-center bus-duct harmonic screening

## In plain words

**Why can a modest harmonic current cause a large voltage disturbance in a server room?**

1. The study generates current waveforms for racks on three phases and separates the contributions at each multiple of the supply frequency.
2. It combines those contributions with their relative timing and applies the network impedance at each frequency.
3. Compare the largest current harmonic with the largest voltage harmonic. They can occur at different frequencies because the wiring responds differently to each one.

**[Explore the simulation in Signal Lab ↗](https://shonzinger-spec.github.io/ee-portfolio/#184)** · [View the plotting code](scripts/plot_results.py)

[![Bus duct harmonics · Phase A and Limit · Harmonic](../docs/motion/184.gif)](https://shonzinger-spec.github.io/ee-portfolio/#184)

**Reading the results**

Compare the phase A current at each harmonic with its screening line. The separate voltage plot shows how the network responds to that current. The order with the largest current need not create the largest voltage distortion.

## Implementation

This Python tool synthesizes a coherent three-phase current waveform for distributed non-linear server PSU loads, extracts per-rack RMS harmonic phasors through order 50, and propagates them through a reduced radial source/transformer/PDU/busway/rack impedance model. It reports individual voltage harmonics, voltage THD, current harmonics as a percentage of demand current, current TDD, and aggregate neutral triplen current. Outputs are `harmonics.csv`, `summary.json`, and `pcc_harmonics.svg`.

## Simulation output

**Recreate the plot** · Install the project dependencies and Matplotlib, then run `PYTHONPATH=. python3 scripts/plot_results.py` from this folder.

![Pcc harmonics](docs/img/pcc_harmonics.png)

## Run

```sh
python3 -m pip install -r requirements.txt
python3 -m pytest -q
python3 harmonics.py --out output/demo
```

## IEEE 519-2022 screening inputs

The bundled 480 V example uses the ≤1 kV voltage class and sets the Table 1 screen to 5% individual voltage distortion and 8% THD. It chooses a Table 2 current-limit row from `Isc/IL`, evaluates individual harmonic current against grouped order limits, and evaluates TDD relative to `IL`. Even harmonics through order 6 receive half the selected individual limit. The values are implemented as a small screening profile and should be checked against the licensed standard and the utility's adopted edition before use.

IEEE 519-2022 is an active standard that establishes harmonic goals at a defined point of common coupling (PCC) and addresses steady-state limits. Formal evaluation includes measurement windows/percentiles and system context; this project only analyzes one 10-cycle synthetic snapshot. The PCC row is the only standards-screened point. Internal transformer, PDU, busway, and rack node spectra are diagnostics, not IEEE compliance locations. A passing result means only that this synthetic snapshot stayed below the configured screening values.

## Model limits

The default PSU spectrum is a configurable set of synthetic odd-harmonic current ratios with deterministic phase diversity. Racks are grouped onto three zones. The radial network uses per-phase lumped R+jX branches whose resistance scales with √h and reactance with h. It omits converter switching detail, frequency-dependent cable skin/proximity effects, transformer nonlinearities, neutral conductor impedance, resonances, interharmonics, measured supply distortion, load variation across standard aggregation windows, and actual utility short-circuit data. It is not a power-quality meter, filter-design package, utility study, or compliance certificate.

References: [IEEE Standards Association: IEEE 519-2022 scope and status](https://standards.ieee.org/ieee/519/10677/); [IEEE Xplore standard record](https://ieeexplore.ieee.org/document/9926021); and [ABB technical note comparing IEEE 519 Table 2 versions](https://library.e.abb.com/public/eb2d80c18b614ca4b0d89d11823878c7/LVD-EOTKN127U-EN_BackupGeneratorsAndHarmonics_RevB.pdf).
