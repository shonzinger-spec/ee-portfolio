# SRAM butterfly and stability simulator

## In plain words

A memory cell must preserve a stored bit both while idle and while connected to the read circuitry. This simulation perturbs the two storage nodes to estimate how large a disturbance the cell can tolerate in each condition.

**[Explore the simulation in Signal Lab ↗](https://shonzinger-spec.github.io/ee-portfolio/#108)** · [View the source data](output/vdd_sweep.csv)

[![SRAM stability · Hold and Read · Supply(V)](../docs/motion/108.gif)](https://shonzinger-spec.github.io/ee-portfolio/#108)

**Reading the results**

Compare the hold and read margins at the same supply voltage. A smaller read margin means less room for disturbance during access. The butterfly curves below show the geometry used to estimate those margins.

## Implementation

A reduced-order 6T SRAM cell tool. It uses square-law CMOS device currents in coupled storage-node KCL differential equations, simulates hold/read/write conditions, generates inverter VTC butterfly plots, estimates the largest inscribed square SNM, and sweeps VDD to show stability scaling.

```bash
python -m pip install -r requirements.txt
MPLCONFIGDIR=/tmp/sram-mpl PYTHONPATH=. python -m sram_snm --input examples/cell.json --output output
MPLCONFIGDIR=/tmp/sram-mpl PYTHONPATH=. pytest -q
bash tests/negative_gate.sh
```

The model uses synthetic transistor parameters and ideal bitline voltage sources. See [model notes](docs/model.md). With the example cell at VDD = 0.8 V, hold SNM is 0.3237 V and read SNM is 0.1622 V, so read disturb roughly halves the margin (`docs/verification.log`). Results are demonstrations and are not foundry SRAM signoff. **Opus review is required before calling this verified.**

## Simulation output

![Butterfly](output/butterfly.png)

![Snm vs vdd](output/snm_vs_vdd.png)

![Transients](output/transients.png)
