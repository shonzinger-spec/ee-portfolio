"""Deterministic PLC traffic generator with a seeded corruption injector.

Framing honesty: every injected fault is LENGTH-PRESERVING (protocol id,
function code, illegal quantities/values, byte-count fields, exception
codes) so the MBAP self-delimiting of the stream survives and the parser
finds every frame at its true position.  A corrupted LENGTH field would
desynchronise the byte stream (the parser would consume the next frame's
header) - that failure mode is covered separately in main.py's V02 with
an ISOLATED single-frame stream where the desync cannot cascade, and by
the truncated TAIL appended at the end of the capture (a snapshot cut
mid-frame, the realistic truncation).
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np


@dataclass(frozen=True)
class TrafficConfig:
    n_transactions: int = 120              # request/response pairs
    seed: int = 9300
    corrupt_frac: float = 0.12             # fraction of frames corrupted
    garbage_frac: float = 0.02             # garbage injections per frame slot
    unit_ids: tuple = (1, 2, 3)
    tail_truncate_bytes: int = 5           # truncated final frame (snapshot cut)

    def __post_init__(self):
        if self.n_transactions <= 0:
            raise ValueError("n_transactions must be positive")
        if not 0.0 <= self.corrupt_frac <= 1.0:
            raise ValueError("corrupt_frac must be in [0, 1]")
        if not 0.0 <= self.garbage_frac <= 1.0:
            raise ValueError("garbage_frac must be in [0, 1]")
        if not self.unit_ids or any(not 1 <= u <= 247 for u in self.unit_ids):
            raise ValueError("unit_ids must be in [1, 247]")

    @property
    def dead_samples(self) -> int:
        return 0                           # parity with process configs


def _mbap(tid: int, unit: int, pdu: bytes) -> bytes:
    return (tid.to_bytes(2, "big") + (0).to_bytes(2, "big")
            + (len(pdu) + 1).to_bytes(2, "big") + bytes([unit])) + pdu


def _fc3_request(tid, unit, start, qty):
    return _mbap(tid, unit, bytes([3]) + start.to_bytes(2, "big")
                 + qty.to_bytes(2, "big"))


def _fc3_response(tid, unit, qty, regs):
    payload = bytes([2 * qty]) + b"".join(int(r).to_bytes(2, "big")
                                          for r in regs)
    return _mbap(tid, unit, bytes([3]) + payload)


def _fc6_request(tid, unit, addr, value):
    return _mbap(tid, unit, bytes([6]) + addr.to_bytes(2, "big")
                 + value.to_bytes(2, "big"))


def _fc6_response(tid, unit, addr, value):
    return _fc6_request(tid, unit, addr, value)   # FC6 response echoes the request


def _fc5_request(tid, unit, addr, on):
    val = 0xFF00 if on else 0x0000
    return _mbap(tid, unit, bytes([5]) + addr.to_bytes(2, "big")
                 + val.to_bytes(2, "big"))


def _fc5_response(tid, unit, addr, on):
    return _fc5_request(tid, unit, addr, on)      # FC5 response echoes the request


def _fc16_request(tid, unit, addr, values):
    qty = len(values)
    return _mbap(tid, unit, bytes([16]) + addr.to_bytes(2, "big")
                 + qty.to_bytes(2, "big") + bytes([2 * qty])
                 + b"".join(int(v).to_bytes(2, "big") for v in values))


def _fc16_response(tid, unit, addr, qty):
    # the FC16 response echoes the starting address and quantity
    return _mbap(tid, unit, bytes([16]) + addr.to_bytes(2, "big")
                 + qty.to_bytes(2, "big"))


def _exception_response(tid, unit, fc, code):
    return _mbap(tid, unit, bytes([fc | 0x80, code]))


@dataclass
class Traffic:
    frames: list                   # raw frame bytes in order
    labels: list                   # per-frame truth: "valid" or error code
    stream: bytes                  # raw byte stream (garbage + tail included)
    truth: dict                    # expected monitor outcomes


def generate_traffic(cfg: TrafficConfig = TrafficConfig()) -> Traffic:
    """Build a deterministic request/response capture with injected faults.

    truth carries the exact expected monitor outcome: n_frames, per-frame
    labels (valid / specific error code), pair count, exception count,
    garbage byte count, and the truncated-tail byte count.
    """
    rng = np.random.default_rng(cfg.seed)
    frames = []
    labels = []
    fc_counts = {}
    n_corrupt = 0
    pairs = 0
    exceptions = 0

    corrupt_ids = set()
    if cfg.corrupt_frac > 0:
        n_cand = cfg.n_transactions * 2
        corrupt_ids = set(rng.choice(
            n_cand, size=int(n_cand * cfg.corrupt_frac),
            replace=False).tolist())

    idx = 1                                  # TIDs start at 1: a TID of 0
    # would alias the protocol-id field of a resync candidate (0x0000)
    regs = [0, 10, 20, 30, 40, 50, 60, 70]
    for t in range(cfg.n_transactions):
        unit = int(cfg.unit_ids[t % len(cfg.unit_ids)])
        kind = t % 4
        if kind == 0:
            qty = int(rng.integers(2, 8))
            regs = [(r + int(rng.integers(1, 99))) % 65536 for r in regs]
            vals = [regs[j % 8] for j in range(qty)]
            fb = [(_fc3_request(idx, unit, 0, qty), "valid"),
                  (_fc3_response(idx, unit, qty, vals), "valid")]
            fc_counts[3] = fc_counts.get(3, 0) + 2
        elif kind == 1:
            addr = int(rng.integers(0, 8))
            val = int(rng.integers(0, 65536))
            fb = [(_fc6_request(idx, unit, addr, val), "valid"),
                  (_fc6_response(idx, unit, addr, val), "valid")]
            fc_counts[6] = fc_counts.get(6, 0) + 2
        elif kind == 2:
            addr = int(rng.integers(0, 16))
            on = bool(t % 2)
            fb = [(_fc5_request(idx, unit, addr, on), "valid"),
                  (_fc5_response(idx, unit, addr, on), "valid")]
            fc_counts[5] = fc_counts.get(5, 0) + 2
        else:
            qty = int(rng.integers(2, 5))
            vals = [int(rng.integers(0, 65536)) for _ in range(qty)]
            fb = [(_fc16_request(idx, unit, 0, vals), "valid"),
                  (_fc16_response(idx, unit, 0, qty), "valid")]
            fc_counts[16] = fc_counts.get(16, 0) + 2
        pairs += 1

        # occasional legitimate exception (illegal data address on FC3)
        if t % 17 == 5:
            fb.append((_exception_response(idx, unit, 3, 2),
                       "valid_exception"))
            exceptions += 1

        for raw, label in fb:
            if idx in corrupt_ids:
                raw, label = _corrupt(raw, label, rng)
                n_corrupt += 1
            frames.append(raw)
            labels.append(label)
            idx += 1

    # stream assembly: garbage injections between frames + truncated tail
    garbage_slots = int(cfg.garbage_frac * len(frames))
    garb_at = set(rng.choice(len(frames) + 1, size=garbage_slots,
                             replace=False).tolist()) \
        if garbage_slots else set()
    n_garb = 0
    stream = bytearray()
    for i, raw in enumerate(frames):
        if i in garb_at:
            g = bytes([int(rng.integers(1, 256))
                       for _ in range(int(rng.integers(1, 4)))])
            stream += g
            n_garb += len(g)
        stream += raw
    tail = frames[-1][:cfg.tail_truncate_bytes] if cfg.tail_truncate_bytes \
        else b""
    # the tail is a SEPARATE snapshot cut: the complete final frame stays,
    # then the cut copy follows so the parser sees a truncated frame end
    stream += tail
    n_garb += len(tail)

    truth = {
        "n_frames": len(frames),
        "labels": labels,
        "fc_counts": fc_counts,
        "pairs": pairs,
        "exceptions": exceptions,
        "garbage_bytes": n_garb,
        "n_corrupt": n_corrupt,
        "tail_bytes": len(tail),
    }
    return Traffic(frames=frames, labels=labels, stream=bytes(stream),
                   truth=truth)


def _corrupt(raw: bytes, label: str, rng):
    """One seeded, STRUCTURE-PRESERVING content fault per call.

    The MBAP stays perfectly formed (protocol 0, consistent length) and
    the function code stays supported - the injected faults are DATA
    faults (illegal quantities, illegal coil states, byte-count
    mismatches, unknown exception codes), which is what a resynchronising
    monitor can reliably flag.  Structural faults (bad protocol id, bad
    function code, corrupted length) are covered by main.py's isolated
    single-frame checks V02/V03 and by the unit tests: inside a byte
    stream they would force the resynchroniser to drop the frame (a real
    monitor cannot relock onto a frame that no longer looks like Modbus),
    which would make the capture's truth model stream-dependent.
    """
    b = bytearray(raw)
    fc = b[7]
    modes = []
    # qty0 applies ONLY to requests (12 bytes total): on a read response
    # those bytes are payload values, not the quantity field
    if fc in (1, 2, 3, 4) and not (fc & 0x80) and len(b) == 12:
        modes.append("qty0")                        # quantity 0 (illegal)
    if fc == 5:
        modes.append("coil")                        # illegal coil state
    if fc == 16 and len(b) >= 13:
        modes.append("bc")                          # byte-count mismatch
    if fc & 0x80:
        modes.append("exc")                         # unknown exception code
    if not modes:
        # read responses: corrupt a payload register value (still valid
        # framing, valid data bounds - counted as valid, exercises the
        # value pipeline rather than the error paths)
        if len(b) >= 12:
            b[10] ^= 0xFF
            return bytes(b), "valid"
        return raw, label
    mode = modes[int(rng.integers(0, len(modes)))]
    if mode == "qty0":
        b[10] = 0
        b[11] = 0
        return bytes(b), "BAD_FC_DATA"
    if mode == "coil":
        b[10] = 0x12
        b[11] = 0x34
        return bytes(b), "BAD_FC_DATA"
    if mode == "bc":
        b[12] = (b[12] + 1) & 0xFF
        return bytes(b), "BAD_FC_DATA"
    b[8] = 0x7F
    return bytes(b), "BAD_EXCEPTION"
