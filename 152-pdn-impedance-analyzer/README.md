# PDN impedance analyzer

## In plain words

**Why can adding more capacitors make a power rail noisier at some frequencies?**

1. The calculation includes each capacitor’s resistance, inductance and mounting path as well as its capacitance. The voltage regulator and the board's power planes are further paths.
2. It combines all the paths in parallel and sweeps frequency. At some frequencies their opposing responses leave the network with a high impedance.
3. A current disturbance at an impedance peak creates a larger voltage disturbance. Compare peaks with the target across the whole band before choosing a capacitor mix.

**[Explore the simulation in Signal Lab ↗](https://shonzinger-spec.github.io/ee-portfolio/#152)** · [View the source data](output/)

[![Power distribution impedance · Impedance · log₁₀(Hz)](../docs/motion/152.gif)](https://shonzinger-spec.github.io/ee-portfolio/#152)

**Reading the results**

The interactive plot uses logarithms on both axes: 6 stands for 1 MHz, 8 for 100 MHz, and −1 for 0.1 Ω. Look for local peaks between low-impedance regions. The branch columns in the frequency sweep show which capacitors are effective on either side of a peak. The lumped model omits board geometry and distributed current paths.

| Peak | Impedance | Between | Target of 50 mΩ |
|---|---|---|---|
| 0.27 MHz | 40 mΩ | regulator and 22 µF | met |
| 2.5 MHz | 25 mΩ | 22 µF and 1 µF | met |
| 13 MHz | 38 mΩ | 1 µF and 100 nF | met |
| 65 MHz | 58 mΩ | 100 nF and 10 nF | missed |
| 209 MHz | 944 mΩ | 100 nF and planes | missed |

Above 318 MHz the remaining inductance keeps the impedance over the target.

## Implementation

A small Python frequency-domain screening tool for a lumped decoupling network. Each capacitor is represented by its ESR, ESL, mounting loop inductance and parallel population count. A simplified plane branch uses plane loss, plane loop inductance, and interplane capacitance; the regulator is a resistance and an inductance. Branch admittances are summed to produce total impedance from 1 kHz through 1 GHz.

## Simulation output

![Impedance](output/demo/impedance.png)

## Run

```sh
python -m pip install -r requirements.txt
python -m pdn --network examples/board.json --out output/demo
python -m pytest -q
bash tests/negative_gate.sh   # breaks 20 rules one at a time
```

Copy `examples/board.json` and enter your own parts. The command writes a CSV sweep, a JSON summary with peaks and ranges over the target, and a plot.

## Interpretation

The example stackup, capacitor values, and target impedance are illustrative synthetic inputs, not measured board data. A peak is reported when it rises at least 1 dB above the higher of the two valleys beside it. The target line is user-configurable and is not a standards limit. See the [model notes](docs/model.md), [review record](OPUS_REVIEW_REQUIRED.md) and [verification log](docs/verification.log).
