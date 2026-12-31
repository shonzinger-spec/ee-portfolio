"""Analyze the current-mode buck loop and write reproducible plots."""
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from buck_control import (BuckConfig, averaged_load_step, loop_stability, slope_compensation,
                          switching_simulation)

DOCS = Path(__file__).resolve().parent / "docs"
STEP_A, SETTLE_S = 1.0, 0.005

config = BuckConfig()
compensation = slope_compensation(config)
stability = loop_stability(config)
averaged = averaged_load_step(config, STEP_A)
switched = switching_simulation(config, 2 * SETTLE_S, lambda t: STEP_A if t >= SETTLE_S - 1e-9 else 0.0)
after = switched["time_s"] > SETTLE_S
deviation = switched["output_v"][after] - config.output_voltage_v
frequency = stability["frequency_hz"]

fig, axes = plt.subplots(3, 1, figsize=(9, 9))
axes[0].loglog(frequency, np.abs(stability["open_loop"]))
axes[0].axhline(1.0, color="black", linestyle="--")
axes[0].set_ylabel("Loop magnitude")
axes[1].semilogx(frequency, stability["phase_deg"])
axes[1].axhline(-180.0, color="black", linestyle="--")
axes[1].set_ylabel("Loop phase (degrees)")
axes[1].set_xlabel("Frequency (Hz)")
for axis in axes[:2]:
    for crossing in stability["gain_crossings_hz"]:
        axis.axvline(crossing, color="red", linestyle=":")
axes[2].plot(averaged["time_s"] * 1000, averaged["output_deviation_v"], label="averaged model")
axes[2].plot((switched["time_s"][after] - SETTLE_S) * 1000, deviation, "--", label="switching simulation, cycle average")
axes[2].set_ylabel("Output deviation (V)")
axes[2].set_xlabel("Time after a 1 A load increase (ms)")
axes[2].legend()
for axis in axes:
    axis.grid(True, which="both", alpha=.3)
fig.suptitle("Peak current-mode synchronous buck loop")
fig.tight_layout()
fig.savefig(DOCS / "loop_response.png", dpi=160)

print("metric,value,unit")
for name, value, unit in (
        ("input_voltage", f"{config.input_voltage_v:.2f}", "V"),
        ("output_voltage", f"{config.output_voltage_v:.2f}", "V"),
        ("duty_ratio", f"{config.duty_ratio:.4f}", "ratio"),
        ("switching_frequency", f"{config.switching_frequency_hz:.0f}", "Hz"),
        ("inductor_rise_slope", f"{compensation['inductor_rise_slope_a_per_s']:.0f}", "A_per_s"),
        ("inductor_fall_slope", f"{compensation['inductor_fall_slope_a_per_s']:.0f}", "A_per_s"),
        ("minimum_slope_compensation", f"{compensation['minimum_compensation_a_per_s']:.0f}", "A_per_s"),
        ("selected_slope_compensation", f"{compensation['selected_compensation_a_per_s']:.0f}", "A_per_s"),
        ("cycle_error_ratio", f"{compensation['cycle_error_ratio']:.3f}", "ratio"),
        ("half_frequency_q", f"{compensation['half_frequency_q']:.2f}", "ratio"),
        ("gain_crossings", len(stability["gain_crossings_hz"]), "count"),
        ("gain_crossover", f"{stability['gain_crossover_hz']:.0f}", "Hz"),
        ("phase_margin", f"{stability['phase_margin_deg']:.1f}", "degrees"),
        ("gain_margin", f"{stability['gain_margin_db']:.1f}", "dB"),
        ("load_step", f"{STEP_A:.1f}", "A"),
        ("largest_dip_averaged_model", f"{-averaged['output_deviation_v'].min() * 1000:.1f}", "mV"),
        ("largest_dip_switching_simulation", f"{-deviation.min() * 1000:.1f}", "mV")):
    print(f"{name},{value},{unit}")
