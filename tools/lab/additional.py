"""Regenerate the fetal ECG and pump control examples from their scenarios."""

from export import project, save
import sys
import numpy as np

sys.path.insert(0, str(project("134")))
sys.path.insert(0, str(project("146")))
from fetal_ecg.model import load_scenario, run_pipeline
from gainpid.model import (
    load_scenario as load_pid,
    simulate,
    interpolate_schedule,
    build_schedule,
)

runs = {}
for file in sorted((project("134") / "examples").glob("*.json")):
    data = run_pipeline(load_scenario(file))
    runs[file.stem.replace("_", " ")] = [
        data["time_s"][:2000],
        data["fetal_clean"][:2000],
    ]
save("134", "Time (s)", "a.u.", "Synthetic fetal estimate", runs, "fetal_ecg/model.py")
name, cfg, segments, disturbances = load_pid(project("146") / "examples/pump.json")
scheduled = simulate(cfg, segments, disturbances)["trace"]
gains = interpolate_schedule(
    build_schedule(cfg), np.mean([cfg.reference_min, cfg.reference_max])
)[:3]
fixed = simulate(cfg, segments, disturbances, fixed_gains=gains)["trace"]
save(
    "146",
    "Time (s)",
    "pu",
    "Reference|Flow",
    {
        "Scheduled": [scheduled[:, i] for i in range(3)],
        "Fixed": [fixed[:, i] for i in range(3)],
    },
    "gainpid/model.py",
    "Controller",
)

for key in ["11", "14", "27", "40"]:
    sys.path.insert(0, str(project(key)))
from vibration import make_dataset
from sdr_fsk import Config, transmit, make_frame
from feeder33.profiles import build_profiles
from fall_fsm.detector import DetectorConfig, generate_scenario, classify

save(
    "11",
    "Time (s)",
    "m/s²",
    "X axis|Y axis",
    {
        label: [np.arange(512) / fs, x[0, :512], x[1, :512]]
        for label, x, fs in make_dataset(seed=9901)
    },
    "vibration/synth.py",
    "Fault class",
)
runs = {}
for snr in [20, 10, 5, 0]:
    signal = transmit(
        make_frame(b"FSK demo"),
        Config(),
        carrier_offset_hz=850,
        timing_offset_samples=13,
        snr_db=snr,
        seed=77,
    )[:800]
    runs[f"{snr} dB"] = [np.arange(len(signal)) / 96, signal.real, signal.imag]
save(
    "14",
    "Time (ms)",
    "a.u.",
    "In phase|Quadrature",
    runs,
    "sdr_fsk/modem.py",
    "Signal-to-noise ratio",
)
profiles = build_profiles()
save(
    "27",
    "Time (h)",
    "pu",
    "Normalized load|Solar availability",
    {
        str(bus): [np.arange(len(s)), profiles["load"], s]
        for bus, s in profiles["solar"].items()
    },
    "feeder33/profiles.py",
    "Solar bus",
)
runs = {}
for name in ["fall", "near_fall", "sit_down", "walking", "device_drop"]:
    cfg = DetectorConfig()
    d = generate_scenario(name, cfg)
    runs[name.replace("_", " ")] = [d["time_s"], classify(d, cfg)["magnitude_g"]]
save("40", "Time (s)", "g", "Acceleration", runs, "fall_fsm/detector.py")

import csv, json

candidates = json.loads((project("26") / "results/design.json").read_text())[
    "candidates"
]
save(
    "26",
    "Candidate rank",
    "W",
    "Copper|Core",
    {
        "Ranked designs": [
            np.arange(1, len(candidates) + 1),
            [c["copper_loss_w"] for c in candidates],
            [c["core_loss_w"] for c in candidates],
        ]
    },
    "results/design.json",
)
sys.path.insert(0, str(project("61")))
from upsrel import Params, build_Q, steady_state

pi = steady_state(build_Q(Params()))
save(
    "61",
    "Failed modules",
    "log₁₀ P",
    "State probability",
    {"Steady state": [np.arange(len(pi)), np.log10(pi)]},
    "main.py",
)
with (project("84") / "output/products.csv").open() as f:
    rows = list(csv.DictReader(f))
save(
    "84",
    "Frequency (MHz)",
    "dBV",
    "Mixer products",
    {"Spectrum": [[float(r[c]) for r in rows] for c in ("frequency_mhz", "peak_dbv")]},
    "output/products.csv",
)
trace = json.loads((project("116") / "output/trace.json").read_text())
cycles = np.arange(trace["end_cycle"] + 1)
save(
    "116",
    "Cycle",
    "events",
    "Arrivals|Handler starts",
    {
        "Interrupt log": [cycles]
        + [
            np.cumsum(
                np.bincount(
                    [r["cycle"] for r in trace["trace"] if r["event"] == name],
                    minlength=len(cycles),
                )
            )
            for name in ["arrival", "handler_start"]
        ]
    },
    "output/trace.json",
)
