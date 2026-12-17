"""Plot the example CAN bus run from main.py: bus occupancy and decoded engine speed."""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from can_sim import Ecu, simulate_bus
from main import payload

# Same periodic sources as the standalone example in main.py.
log = simulate_bus([
    Ecu("engine", 0x120, 10, lambda t: payload(1800 + t % 300, 92.0)),
    Ecu("brakes", 0x080, 20, lambda t: payload(0, 35.0)),
    Ecu("battery", 0x220, 50, lambda t: payload(2400, 28.0)),
], 100)
names = ["brakes", "engine", "battery"]
ids = {r["source"]: r["identifier"] for r in log}
colors = {"brakes": "tab:red", "engine": "tab:blue", "battery": "tab:green"}
fig, (a1, a2) = plt.subplots(2, 1, figsize=(10, 6), sharex=True, gridspec_kw={"height_ratios": [2, 1.3]})
for r in log:
    y = names.index(r["source"])
    a1.broken_barh([(r["start_ms"], r["end_ms"] - r["start_ms"])], (y - 0.35, 0.7), color=colors[r["source"]])
    for loser in r["arbitration_losers"]:
        a1.annotate("", xy=(r["end_ms"], names.index(loser)), xytext=(r["start_ms"], names.index(loser)),
                    arrowprops=dict(arrowstyle="->", color="gray", lw=0.8))
a1.set_yticks(range(3)); a1.set_yticklabels([f"{n} (0x{ids[n]:03X})" for n in names])
a1.set_ylabel("ECU (CAN ID)")
a1.set_title("Classical CAN bus, 500 kbit/s: frames on the bus (gray arrows = arbitration losers waiting)")
a1.grid(axis="x", alpha=0.3)
a1.legend(handles=[plt.Rectangle((0, 0), 1, 1, color=colors[n], label=n) for n in names], loc="upper right", ncol=3)
eng = [r for r in log if r["source"] == "engine"]
rpm = [int.from_bytes(bytes.fromhex(r["payload_hex"])[:2], "big") for r in eng]
a2.step([r["start_ms"] for r in eng], rpm, where="post", color="tab:blue", marker="o", ms=4, label="engine speed (decoded)")
a2.set_xlabel("Time (ms)"); a2.set_ylabel("Speed (rpm)"); a2.grid(alpha=0.3); a2.legend(loc="upper left")
fig.tight_layout()
out = os.path.join(os.path.dirname(__file__), "..", "docs", "img", "can_bus_timeline.png")
fig.savefig(out, dpi=150)
print("wrote", os.path.normpath(out))
