# Data-center bus-duct harmonic screening

## In plain words

**Why can a modest harmonic current cause a large voltage disturbance in a server room?**

1. The study generates current waves for racks on three phases and separates them into multiples of the supply frequency.
2. It adds the racks with their small timing differences and solves the supply circuit at each frequency, with and without a power-factor capacitor.
3. Compare the largest current harmonic with the largest voltage harmonic. They occur at different frequencies, because capacitor and supply together react strongly to one of them.

**[Explore the simulation in Signal Lab ↗](https://shonzinger-spec.github.io/ee-portfolio/#184)** · [View the plotting code](scripts/plot_results.py)

[![Bus duct harmonics · Without capacitor and With capacitor · Harmonic](../docs/motion/184.gif)](https://shonzinger-spec.github.io/ee-portfolio/#184)

**Reading the results**

The preview shows the voltage disturbance at each harmonic.

| | Without capacitor | With capacitor |
|---|---|---|
| Largest harmonic in the racks' current | 3rd, 5 % | 3rd, 5 % |
| Current of the racks at the 11th | 1.1 % | 1.1 % |
| Voltage at the 11th | 1.5 % | 23 % |
| Voltage distortion in all | 4.5 % | 24 % (limit 8 %) |
| Current distortion at the supply | 7.0 % (limit 5 %) | 19 % |

The capacitor is there to improve the power factor. But with the inductance of the supply it forms a circuit that swings at 11.1 times the supply frequency. The small 11th harmonic pushes it at just the right rhythm. Another capacitor size, or an inductor in series with it, moves this point away.

Even without the capacitor, the current is slightly above the limit for such a weak supply.

## Implementation

This Python tool builds three-phase current waves of server power supplies, separates them into harmonics up to order 50, and solves a supply circuit with source, capacitor, transformer, three distribution zones and racks. It reports voltage and current distortion, the limits that apply, and the current in the neutral conductor.

## Simulation output

**Recreate the plot** · Install the project dependencies and Matplotlib, then run `python3 scripts/plot_results.py` from this folder.

![Pcc harmonics](docs/img/pcc_harmonics.png)

## Run

```sh
python3 -m pip install -r requirements.txt
python3 -m pytest -q
python3 harmonics.py --out output/demo
tests/negative_gate.sh   # breaks 21 rules one at a time
```

## IEEE 519-2022 screening inputs

The bundled 480 V example uses the ≤1 kV voltage class and sets the Table 1 screen to 5% individual voltage distortion and 8% THD. It chooses a Table 2 current-limit row from `Isc/IL`, evaluates individual harmonic current against grouped order limits, and evaluates TDD relative to `IL`. Even harmonics through order 6 receive half the selected individual limit. The values are implemented as a small screening profile and should be checked against the licensed standard and the utility's adopted edition before use.

IEEE 519-2022 is an active standard that establishes harmonic goals at a defined point of common coupling (PCC) and addresses steady-state limits. Formal evaluation includes measurement windows/percentiles and system context; this project only analyzes one 10-cycle synthetic snapshot. Only the connection point is compared with limits, not the points inside the building. A passing result means only that this synthetic snapshot stayed below the configured screening values.

## Model limits

All currents and impedances are synthetic. Resistance grows with the square root of the frequency as a simple stand-in for the skin effect. Left out are converter switching, transformer saturation, the resistance of the neutral, harmonics between the whole orders, changes of load over time, and measured supply data. It is not a power-quality meter, filter design, utility study or compliance certificate.

See the [model notes](docs/model.md), [review record](OPUS_REVIEW_REQUIRED.md) and [verification log](docs/verification.log).

References: [IEEE Standards Association: IEEE 519-2022 scope and status](https://standards.ieee.org/ieee/519/10677/); [IEEE Xplore standard record](https://ieeexplore.ieee.org/document/9926021); and [ABB technical note comparing IEEE 519 Table 2 versions](https://library.e.abb.com/public/eb2d80c18b614ca4b0d89d11823878c7/LVD-EOTKN127U-EN_BackupGeneratorsAndHarmonics_RevB.pdf).
