# Signal Lab

[Launch the lab](https://shonzinger-spec.github.io/ee-portfolio/) or run `python3 -m http.server 8000 --directory docs` from the repository root and open [localhost](http://localhost:8000/).

## What the controls change

- **Live models** calculate a new curve in JavaScript. Project 01 applies Ohm’s law to the simulated load profile. Project 82 sums the fields of a phased array using nine-bit phase commands. Project 86 calculates the noise-free I/Q components of the first radar chirp. Its GIF and downloadable reference data include the seeded noise from the original model.
- **Recorded runs** select precomputed inputs, scenarios or signals where available. The source data link downloads the original display dataset, including all available cases. Project 16 is the hearing aid and 16v is the Volt-VAR controller.
- **Logic replays** come from the existing Icarus Verilog testbenches. The selector lists transitions for individual signals. Signals with unknown states, constant levels or very wide buses are omitted.

The horizontal axis identifies the independent variable. Some sweeps show component values, locations, trial counts or frequency. Playback speed controls how fast the cursor traverses the plot. The readout uses the nearest displayed sample, or the last transition for a stepped signal. Sparse sweeps connect discrete samples for readability. Long records retain local extrema and endpoints. Use the original project for full-resolution analysis.

All results are educational simulations or synthetic examples. The lab does not provide medical advice, hardware validation or operating settings.

## Rebuild

Run from the repository root with Python 3.13, NumPy, Matplotlib, Pillow, SciPy, Node.js 22+ and the individual projects’ dependencies. Some examples also need Icarus Verilog, a C compiler, ngspice or OpenDSS. Run in a clean checkout so local experiment outputs do not affect the CSV selection.

```sh
python3 tools/lab/export.py
python3 tools/lab/recordings.py
python3 tools/lab/additional.py
python3 tools/lab/profiles.py
python3 tools/lab/figures.py
python3 tools/lab/examples.py
for script in [0-9]*/scripts/waveform.sh; do
  EE_LAB_EXPORT=1 sh "$script" || exit 1
done
python3 tools/lab/render.py
python3 tools/lab/verify.py
```

The exporters write one JSON file per project. Each case contains an array of horizontal coordinates followed by one array per channel. The source path is relative to the corresponding project folder. The plotting adapters read numeric line data from Matplotlib before the figure is saved. When changing project plots, check the line labels and units against the selections in `channels.txt` and `figures.py`.

The renderer uses the first case for the README animation and reads the project titles and groups from the gallery pages. The verification script checks the live formulas against Python, validates the trace arrays and opens every GIF.
