"""Plot UART packetizer fault sweeps by driving the real C99 CLI via main.py helpers."""
import random
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import main as v

with tempfile.TemporaryDirectory(prefix="uart-plot-") as tmp:
    cli = v.compile_cli(ROOT, Path(tmp))

    # Sweep 1: same construction as check B01 (one payload bit cleared in 30 of 300 frames).
    rng = random.Random(1307)
    n1 = 300
    hit = set(rng.sample(range(n1), 30))
    stream = bytearray()
    for i in range(n1):
        payload = bytes((i * 37 + k) & 0xFF for k in range(16))
        wire = bytearray(v.encode_packet(cli, i, payload))
        if i in hit:
            wi, bi = v.select_clearable_payload_bit(wire, i, payload, rng)
            wire[wi] &= 0xFF ^ (1 << bi)
        stream.extend(wire)
    pk1, st1 = v.parse_stream(cli, bytes(stream))
    got1 = {s for s, _ in pk1}

    # Sweep 2: same construction as check B02 (even frames cut short).
    rng2 = random.Random(2207)
    n2 = 120
    cut_set = set()
    stream2 = bytearray()
    for i in range(n2):
        payload = bytes((i * 19 + k) & 0xFF for k in range(16))
        wire = v.encode_packet(cli, 0x8000 + i, payload)
        if i % 2 == 0:
            stream2.extend(wire[: rng2.randrange(1, len(wire) - 1)])
            cut_set.add(i)
        else:
            stream2.extend(wire)
    pk2, st2 = v.parse_stream(cli, bytes(stream2))
    got2 = {s - 0x8000 for s, _ in pk2}

    # Wire overhead: encoded length vs payload length, plain vs all-reserved bytes.
    lens = list(range(0, v.MAX_PAYLOAD + 1, 16))
    plain = [len(v.encode_packet(cli, 1, b"A" * n)) for n in lens]
    reserved = [len(v.encode_packet(cli, 1, bytes([v.SOF]) * n)) for n in lens]

fig, axes = plt.subplots(3, 1, figsize=(10, 6.5), gridspec_kw={"height_ratios": [1, 1, 1.6]})

def strip(ax, n, bad, got, title, bad_label):
    for i in range(n):
        ax.bar(i, 1, width=1.0, color="tab:green" if i in got else "tab:red", linewidth=0)
    ax.set_xlim(-0.5, n - 0.5); ax.set_yticks([])
    ax.set_xlabel("Frame index in stream"); ax.set_title(title, fontsize=10)
    ax.legend(handles=[plt.Rectangle((0, 0), 1, 1, color="tab:green", label="delivered by receiver"),
                       plt.Rectangle((0, 0), 1, 1, color="tab:red", label=bad_label)],
              loc="center left", bbox_to_anchor=(1.01, 0.5), fontsize=8)

strip(axes[0], n1, hit, got1, f"300-frame stream, 1 payload bit cleared in some frames (CRC errors counted: {st1['crc_errors']})", "rejected frame (CRC)")
strip(axes[1], n2, cut_set, got2, f"120-frame stream, every other frame truncated (framing errors counted: {st2['framing_errors']})", "discarded (truncated)")
axes[2].plot(lens, plain, "o-", label="payload of plain bytes")
axes[2].plot(lens, reserved, "s-", label="payload of reserved 0x7E bytes (each escaped)")
axes[2].set_xlabel("Payload length (bytes)"); axes[2].set_ylabel("Encoded frame length (bytes)")
axes[2].set_title("Wire size from the C encoder", fontsize=10); axes[2].grid(alpha=0.3); axes[2].legend(loc="center left", bbox_to_anchor=(1.01, 0.5), fontsize=8)
fig.suptitle("UART packetizer (C99, CRC-32): receiver behaviour on corrupted streams", fontsize=12)
fig.tight_layout(h_pad=2.0)
out = ROOT / "docs" / "img" / "uart_fault_sweeps.png"
fig.savefig(out, dpi=150)
print("wrote", out)
