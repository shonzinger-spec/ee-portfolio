"""Run the default harmonic analysis and save docs/img/pcc_harmonics.png."""
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from harmonics import analyze  # noqa: E402


def main() -> None:
    rows, summary = analyze()
    pcc = [r for r in rows if r["node"] == "PCC" and r["phase"] == "A"]
    h = [r["harmonic"] for r in pcc]

    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(10, 7), sharex=True, constrained_layout=True)
    ax1.stem(h, [r["current_pct_il"] for r in pcc], linefmt="#176b87", markerfmt="o", basefmt=" ", label="PCC phase A current")
    ax1.plot(h, [r["current_limit_pct_il"] for r in pcc], color="#a54c39", ls="--", drawstyle="steps-mid", label="selected current screen")
    ax1.set_ylabel("Harmonic current (% of IL)")
    ax1.legend()
    ax2.stem(h, [r["voltage_pct_fundamental"] for r in pcc], linefmt="#6a4c93", markerfmt="o", basefmt=" ", label="PCC phase A voltage")
    ax2.plot(h, [r["voltage_limit_pct"] for r in pcc], color="#a54c39", ls="--", drawstyle="steps-mid", label="individual voltage screen")
    ax2.set_ylabel("Harmonic voltage (% of fundamental)")
    ax2.set_xlabel("Harmonic order")
    ax2.legend()
    for ax in (ax1, ax2):
        ax.grid(alpha=0.25)
    fig.suptitle("Data-center PSU harmonics at the PCC (synthetic 480 V model, single window)")

    out = ROOT / "docs" / "img" / "pcc_harmonics.png"
    out.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out, dpi=150)
    print(f"wrote {out}")


if __name__ == "__main__":
    main()
