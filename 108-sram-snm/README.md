# SRAM butterfly and stability simulator

## In plain words

**How much electrical noise can a memory cell tolerate before it loses a bit?**

1. The model connects two inverting circuits so that each keeps the other in its current state. It simulates holding, reading and writing a bit.
2. The program overlays their voltage response curves and fits a square into the space between them.
3. The square’s side estimates the tolerable disturbance. Comparing hold, read and write conditions shows how access affects the stored value, and random differences between transistors show how far real cells may fall short.

**[Explore the simulation in Signal Lab ↗](https://shonzinger-spec.github.io/ee-portfolio/#108)** · [View the source data](output/vdd_sweep.csv)

[![SRAM stability · Hold and Read · Supply(V)](../docs/motion/108.gif)](https://shonzinger-spec.github.io/ee-portfolio/#108)

**Reading the results**

Compare the hold and read margins at the same supply voltage. A smaller read margin means less room for disturbance during access. The write margin is the highest bit-line voltage that still flips the cell. In the example it shrinks fastest as the supply falls, and is the smallest of the three at 0.55 V.

At 0.8 V, with 25 mV of random threshold difference (one sigma) in each transistor:

| Margin | Matched cell | Average | Worst of 300 | Average in units of its spread |
|---|---|---|---|---|
| Hold | 0.324 V | 0.313 V | 0.282 V | 30 |
| Read | 0.162 V | 0.149 V | 0.102 V | 10.9 |
| Write | 0.248 V | 0.247 V | 0.175 V | 8.1 |

Writing has a larger margin than reading, yet it is closer to failure because it varies more. Large memories need about six.

## Implementation

A reduced-order 6T SRAM cell tool. It uses square-law CMOS device currents in coupled storage-node KCL differential equations, simulates hold/read/write conditions, generates inverter VTC butterfly plots, finds the largest inscribed square (static noise margin, SNM) and the write margin, sweeps VDD, and repeats the margins for cells with random mismatch.

```bash
python -m pip install -r requirements.txt
MPLCONFIGDIR=/tmp/sram-mpl PYTHONPATH=. python -m sram_snm --input examples/cell.json --output output
MPLCONFIGDIR=/tmp/sram-mpl PYTHONPATH=. pytest -q
bash tests/negative_gate.sh   # breaks 20 rules one at a time
```

The model uses synthetic transistor parameters and ideal bitline voltage sources. Results are demonstrations and are not foundry SRAM signoff. See the [model notes](docs/model.md), [review record](OPUS_REVIEW_REQUIRED.md) and [verification log](docs/verification.log).

## Simulation output

![Butterfly](output/butterfly.png)

![Snm vs vdd](output/snm_vs_vdd.png)

![Mismatch](output/mismatch.png)

![Transients](output/transients.png)
