"""Analyze the current-mode buck loop and write reproducible plots."""
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from buck_control import BuckConfig, loop_stability, simulate_reference_step, slope_compensation

ROOT = Path(__file__).resolve().parent
DOCS = ROOT / "docs"
DOCS.mkdir(exist_ok=True)
config = BuckConfig()
compensation = slope_compensation(config)
stability = loop_stability(config)
step = simulate_reference_step(config)
frequency = stability["frequency_hz"]
loop = stability["open_loop"]
fig, axes = plt.subplots(3, 1, figsize=(9, 9))
axes[0].loglog(frequency, np.abs(loop))
axes[0].axhline(1.0, color="black", linestyle="--")
if stability["gain_crossover_hz"] is not None:
    axes[0].axvline(stability["gain_crossover_hz"], color="red", linestyle=":")
axes[0].set_ylabel("Loop magnitude"); axes[0].grid(True, which="both", alpha=.3)
axes[1].semilogx(frequency, np.unwrap(np.angle(loop)) * 180 / np.pi)
axes[1].axhline(-180.0, color="black", linestyle="--")
axes[1].set_ylabel("Loop phase (degrees)"); axes[1].grid(True, which="both", alpha=.3)
axes[2].plot(step["time_s"] * 1000, step["output_deviation_v"])
axes[2].axhline(.01, color="black", linestyle="--")
axes[2].set_ylabel("Output deviation (V)"); axes[2].set_xlabel("Time (ms)")
fig.suptitle("Peak current-mode synchronous buck loop")
fig.tight_layout()
fig.savefig(DOCS / "loop_response.png", dpi=160)

print("metric,value,unit")
print(f"input_voltage,{config.input_voltage_v:.2f},V")
print(f"output_voltage,{config.output_voltage_v:.2f},V")
print(f"duty_ratio,{config.duty_ratio:.4f},ratio")
print(f"switching_frequency,{config.switching_frequency_hz:.1f},Hz")
print(f"inductance,{config.inductance_h:.8f},H")
print(f"capacitance,{config.capacitance_f:.8f},F")
print(f"inductor_rise_slope,{compensation['inductor_rise_slope_a_per_s']:.2f},A_per_s")
print(f"inductor_fall_slope,{compensation['inductor_fall_slope_a_per_s']:.2f},A_per_s")
print(f"minimum_slope_compensation,{compensation['minimum_compensation_a_per_s']:.2f},A_per_s")
print(f"selected_slope_compensation,{compensation['selected_compensation_a_per_s']:.2f},A_per_s")
print(f"modulator_gain,{compensation['modulator_gain_duty_per_v']:.4f},duty_per_V")
print(f"gain_crossover,{stability['gain_crossover_hz']:.3f},Hz")
print(f"phase_margin,{stability['phase_margin_deg']:.3f},degrees")
print(f"gain_margin,{stability['gain_margin_db']},dB")
print(f"reference_step_final,{step['output_deviation_v'][-1]:.6f},V")
print(f"reference_step_peak,{np.max(np.abs(step['output_deviation_v'])):.6f},V")
