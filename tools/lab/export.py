"""Export small display datasets from the portfolio models and recorded CSV files."""

import json
from pathlib import Path
import sys
import subprocess

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "docs/data"


def project(key):
    return ROOT / "16-hearingaid" if key == "16" else next(ROOT.glob(key + "-*"))


def save(key, axis, unit, names, cases, source, parameter="Scenario"):
    data = dict(
        axis=axis,
        unit=unit,
        names=names.split("|"),
        source=source,
        parameter=parameter,
        cases={},
    )
    for label, arrays in cases.items():
        x, *ys = [np.asarray(col, dtype=float) for col in arrays]
        assert len(x) >= 3 and np.all(np.diff(x) > 0), (key, label)
        assert len(ys) == len(data["names"])
        # Preserve local extremes as well as endpoints for narrow transients.
        if len(x) > 2000:
            indices = {0, len(x) - 1}
            for chunk in np.array_split(np.arange(len(x)), 420):
                for y in ys:
                    indices.update([chunk[y[chunk].argmin()], chunk[y[chunk].argmax()]])
            ix = sorted(indices)
        else:
            ix = slice(None)
        data["cases"][label] = [
            [float(f"{v:.10g}") for v in col[ix]] for col in [x, *ys]
        ]
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / (key + ".json")).write_text(
        json.dumps(data, allow_nan=False, separators=(",", ":")) + "\n"
    )


def models(k):
    sys.path.insert(0, str(project(k)))
    if k == "86":
        from fmcw.model import Config, Target, generate_dechirped_cube

        runs = {}
        for r in [25, 10, 40, 60]:
            cfg = Config(targets=(Target(r, 8, 0.7), Target(52, -5, 0.45)))
            z = np.array(generate_dechirped_cube(cfg)[0])
            runs[f"{r} m"] = [
                np.arange(len(z)) * 1e6 / cfg.sample_rate_hz,
                z.real,
                z.imag,
            ]
        save(
            k,
            "Time (µs)",
            "a.u.",
            "In phase|Quadrature",
            runs,
            "fmcw/model.py",
            "First target range",
        )
        return
    import main as m

    runs = {}
    if k == "01":
        d = m.analog_transient()
        save(
            k,
            "Time (ms)",
            "A",
            "Load",
            {"Rail transient": [d["t"] * 1000, d["i"]]},
            "main.py",
        )
    if k == "02":
        for r in [1.6667, 2, 2.5, 4, 7.5, 10]:
            t, v = m.closed_loop(events=((0.020, 10), (0.030, r), (0.045, 10)))
            runs[f"{r} Ω"] = [t * 1000, v]
        save(k, "Time (ms)", "V", "Output", runs, "main.py", "Load at 30–45 ms")
    if k == "06":
        for bpm in [72, 48, 96, 120]:
            d = m.generate_recording(6, m.FS_HZ, 97.0, bpm, seed=11)
            runs[f"{bpm} bpm"] = [d.time_s, d.ir_counts]
        save(k, "Time (s)", "counts", "Infrared", runs, "main.py", "Pulse rate")
    if k == "07":
        cuts = m.pump.fault_tree("H2_UNDER_DELIVERY").minimal_cut_sets()
        for life in [20000, 10000, 30000]:
            a = (
                m.simulate(
                    m.pump.markov_twin_components(),
                    {"H2": cuts},
                    float(life),
                    2000,
                    99,
                    chunk_size=500,
                )
                .hazards["H2"]
                .onsets
            )
            n = np.arange(1, len(a) + 1)
            runs[f"{life:,} h"] = [n, np.cumsum(a) / n]
        save(
            k,
            "Monte Carlo trials",
            "onsets / life",
            "Running mean",
            runs,
            "main.py",
            "Modeled lifetime",
        )
    if k == "08":
        for bpm in [70, 55, 90, 110]:
            mon = m.NibpMonitor(m.MonitorConfig(ratios=m.TEXTBOOK_RATIOS))
            d = mon.run(
                m.edge_subject(dict(hr_bpm=float(bpm))), seed=m.SEED_MODEL_CHECK
            ).traces[0]
            runs[f"{bpm} bpm"] = [d.time_s, d.pressure_mmhg]
        save(k, "Time (s)", "mmHg", "Cuff pressure", runs, "main.py", "Heart rate")
    if k == "09":
        for pct in [60, 30, 45, 75]:
            subject = m.sample_subject(
                np.random.default_rng(m.SEED_MODEL), pct_mvc=float(pct)
            )
            d, _ = m.simulate(subject, seed=m.SEED_MODEL)
            runs[f"{pct}% MVC"] = m.window_mnf_mdf(
                d.recording.data_uv[0], m.FS_HZ, m.SpectralConfig()
            )
        save(k, "Time (s)", "Hz", "Mean|Median", runs, "main.py", "Contraction")
    if k == "10":
        for bpm in [72, 48, 60, 90, 110, 135]:
            d = m.generate_ecg(duration_s=6, heart_rate_bpm=bpm, seed=4101)
            runs[f"{bpm} bpm"] = [
                np.arange(len(d.voltage_mv)) / d.sampling_hz,
                d.voltage_mv,
            ]
        save(k, "Time (s)", "mV", "Synthetic ECG", runs, "main.py", "Heart rate")
    if k == "13":
        import tempfile

        with tempfile.TemporaryDirectory() as tmp:
            cli = m.compile_cli(project(k), Path(tmp))
            n = list(range(0, m.MAX_PAYLOAD + 1, 4))
            for byte in [b"A", bytes([m.SOF])]:
                runs["Plain" if byte == b"A" else "Reserved"] = [
                    n,
                    [len(m.encode_packet(cli, 1, byte * i)) for i in n],
                ]
        save(
            k,
            "Payload (bytes)",
            "bytes",
            "Wire length",
            runs,
            "main.py",
            "Payload pattern",
        )
    if k == "15":
        subject = m.sample_subject(np.random.default_rng(m.SEED_MODEL))
        for state in [True, False]:
            d, _ = m.simulate(
                subject,
                24,
                m.SEED_MODEL,
                start_open=state,
                open_block_s=24,
                relax_block_s=24,
            )
            y = d.data_uv[: int(2 * m.FS_HZ), m.CHANNEL_LABELS.index("O1")]
            runs["Eyes open" if state else "Relaxed"] = [np.arange(len(y)) / m.FS_HZ, y]
        save(k, "Time (s)", "µV", "O1 electrode", runs, "main.py", "Session")
    if k == "16":
        fs = m.FS_CHECK_HZ
        fc = m.band_center_freqs_hz(m.BAND_EDGES_HZ, fs)[3]
        for level in [-12, -24, -36, -48]:
            burst = m.tone_burst(fs, fc, level, on_s=2.0, off_s=2.0, ramp_ms=0.5)
            y = (
                m.build_pipeline()
                .process(np.r_[np.zeros(int(0.05 * fs)), burst])
                .band_gain_db[3]
            )
            runs[f"{level} dBFS"] = [np.arange(len(y)) / fs, y]
        save(k, "Time (s)", "dB", "Band 4 gain", runs, "main.py", "Tone level")
    if k == "29":
        for load in [8, 4, 16]:
            levels = np.linspace(0.1, 0.8, 15).tolist()
            results = m.sweep_output_levels(
                m.AmplifierConfig(load_resistance_ohm=load), levels
            )
            runs[f"{load} Ω"] = [levels, [r.efficiency_percent for r in results]]
        save(k, "Input amplitude", "%", "Efficiency", runs, "main.py", "Load")


if __name__ == "__main__":
    if len(sys.argv) > 1:
        models(sys.argv[1])
    else:
        for key in "01 02 06 07 08 09 10 13 15 16 29 86".split():
            subprocess.run(
                [sys.executable, __file__, key], cwd=project(key), check=True
            )
