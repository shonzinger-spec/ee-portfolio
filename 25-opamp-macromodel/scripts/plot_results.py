"""Run the project's ngspice decks with waveform export and plot them.

Run from the project folder: python3 scripts/plot_results.py  ->  docs/img/opamp_results.png
The decks are the ones in tests/decks (ac_noise.cir, current_limit.cir) with the
.control blocks extended to write data; the model is opamp_model/generic_opamp.sub.
"""
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
NGSPICE = shutil.which("ngspice") or str(Path.home() / ".local/bin/ngspice")
MODEL = ROOT / "opamp_model" / "generic_opamp.sub"


def run(deck_name: str, after: str, extra: str, tmp: Path) -> None:
    text = (ROOT / "tests" / "decks" / deck_name).read_text()
    text = re.sub(r"\.include\s+\S+", ".include generic_opamp.sub", text)
    if after:
        text = re.sub(r"(?m)^(%s.*)$" % after, lambda m: m.group(1) + "\nwrdata ac.txt vdb(out) vp(out)", text, count=1)
    text = text.replace(".endc", extra + "\n.endc")
    deck = tmp / deck_name
    deck.write_text(text)
    res = subprocess.run([NGSPICE, "-b", str(deck)], cwd=tmp, capture_output=True,
                         text=True, timeout=120, check=False)
    if res.returncode != 0:
        raise SystemExit(res.stdout + res.stderr)


def main() -> None:
    with tempfile.TemporaryDirectory(prefix="opamp-plot-") as t:
        tmp = Path(t)
        shutil.copyfile(MODEL, tmp / MODEL.name)
        run("ac_noise.cir", "ac dec", "setplot noise1\nwrdata noise.txt onoise_spectrum", tmp)
        run("current_limit.cir", "", "wrdata tran.txt v(out) load_current v(in)", tmp)
        ac = np.loadtxt(tmp / "ac.txt")
        noise = np.loadtxt(tmp / "noise.txt")
        tran = np.loadtxt(tmp / "tran.txt")

    fig, ax = plt.subplots(2, 2, figsize=(10, 6))
    a = ax[0, 0]
    a.semilogx(ac[:, 0], ac[:, 1], label="Follower gain")
    a.set_ylabel("Gain (dB)")
    a.set_xlabel("Frequency (Hz)")
    a.set_title("Unity follower AC response")
    a2 = a.twinx()
    a2.semilogx(ac[:, 0], np.degrees(ac[:, 3]) if np.max(np.abs(ac[:, 3])) < 7 else ac[:, 3],
                color="tab:orange", label="Phase")
    a2.set_ylabel("Phase (deg)")
    h1, l1 = a.get_legend_handles_labels()
    h2, l2 = a2.get_legend_handles_labels()
    a.legend(h1 + h2, l1 + l2, loc="lower left", fontsize=8)
    a.grid(alpha=0.3, which="both")

    a = ax[0, 1]
    a.loglog(noise[:, 0], noise[:, 1], label="Output noise (follower, 10 kOhm load)")
    a.set_xlabel("Frequency (Hz)")
    a.set_ylabel("Output noise density (V/sqrt(Hz))")
    a.set_title("Output noise spectrum")
    a.legend(fontsize=8)
    a.grid(alpha=0.3, which="both")

    a = ax[1, 0]
    a.plot(tran[:, 0] * 1e3, tran[:, 5], "--", color="gray", label="v(in), 10 V pulse")
    a.plot(tran[:, 0] * 1e3, tran[:, 1], label="v(out)")
    a.set_xlabel("Time (ms)")
    a.set_ylabel("Voltage (V)")
    a.set_title("Follower with 10 Ohm load, 10 V pulse input")
    a.legend(fontsize=8)
    a.grid(alpha=0.3)

    a = ax[1, 1]
    a.plot(tran[:, 0] * 1e3, tran[:, 3] * 1e3, color="tab:red", label="Load current")
    a.set_xlabel("Time (ms)")
    a.set_ylabel("Load current (mA)")
    a.set_title("Output current under overload")
    a.legend(fontsize=8)
    a.grid(alpha=0.3)

    fig.tight_layout()
    out = ROOT / "docs" / "img" / "opamp_results.png"
    out.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out, dpi=150)
    print(f"Wrote {out}")


if __name__ == "__main__":
    main()
