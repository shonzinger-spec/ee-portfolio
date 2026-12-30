# 132 — Closed-Loop Anesthesia Risk-Control Simulation

## In plain words

**What happens to a feedback controller when its monitor falls behind?**

1. A dimensionless simulation sends a control request into a model whose response changes gradually. The monitor reports that response after a delay.
2. The controller adjusts its request using the reported value. An independent supervisor checks whether the reading is valid and recent enough to use.
3. Compare a slow but valid response with a stale reading. The example tests software behavior under uncertainty and provides no clinical dosing guidance.

**[Explore the simulation in Signal Lab ↗](https://shonzinger-spec.github.io/ee-portfolio/#132)** · [View the source data](output/)

[![Anesthesia feedback model · Synthetic BIS · Time (s)](../docs/motion/132.gif)](https://shonzinger-spec.github.io/ee-portfolio/#132)

**Reading the results**

Compare the nominal run with monitor dropout. The preview shows the simulator’s internal index, which can keep changing while the controller lacks a valid reading. In the freeze case the monitor repeats one value while claiming to be valid, and the supervisor stops the command 0.4 s later. The full log also records monitor validity and the supervisor’s response. All quantities are synthetic.

## Implementation

An **educational, dimensionless** simulation of a separated controller, synthetic PK/PD plant, delayed BIS-like monitor, and fail-safe supervisor. The goal is to demonstrate software hazard controls under nominal, patient-parameter variation, dropped-monitor and frozen-monitor scenarios.

> **This is not clinical software.** It contains no real propofol concentration, dose, or infusion-rate units, uses no patient-derived model, is not validated for anesthesia, and must never be used to set or control a real infusion. BIS-like output is a synthetic observation and is not a complete measure of a patient's state.

## Simulation output

![Loop plot](output/nominal/loop_plot.svg)

## Run

Python 3.10+ and NumPy are required.

```sh
python -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
python -m anesthesia_sim --scenario examples/nominal.json --output output/nominal
python -m unittest discover -s tests -v
```

The CLI writes JSON, CSV, and an SVG trace. The monitor dropout and freeze cases demonstrate a latched zero command. A zero command is not a safe state for a real patient, who could wake; the risk analysis lists this as unmitigated. Read [model and risk controls](docs/model.md), [risk analysis](docs/risk_analysis.md), [verification](docs/verification.log), and the [review record](OPUS_REVIEW_REQUIRED.md).

## Safety framing

ISO 14971 defines a medical-device risk-management process. This student simulation is **not ISO 14971 compliant** and does not contain the clinical risk analysis, usability work, software lifecycle evidence, clinical validation, independent verification, or regulatory quality-system controls needed for a medical device. The BIS monitor is an adjunct measurement with known limitations; this toy controller is deliberately incapable of issuing clinically meaningful dose instructions.

References: [ISO 14971:2019 overview](https://www.iso.org/standard/72704.html), [BIS monitoring overview](https://www.ncbi.nlm.nih.gov/books/NBK539809/), and a peer-reviewed overview of propofol PK/PD model validation challenges at [PubMed](https://pubmed.ncbi.nlm.nih.gov/20190259/).
