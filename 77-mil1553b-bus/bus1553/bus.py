"""BC / RT / BM bus simulation with response-timeout fault injection.

The bus runs at 1 Mbps (1 us bit-time, 20 us per word).  After a command
word the addressed RT must start answering within TIMEOUT_HALF_BITS
half-bits (14 us); if it does not, the BC records a timeout, retries the
message once, then records a fault.  The BM passively logs every word
waveform and never drives the bus.  Idle between messages is a 1.5
bit-time low gap (2 half-bits) - tracked as ('idle', n) events.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .word import WORD_HALF_BITS, decode_word, encode_word, pack_cmd, \
    unpack_cmd

TIMEOUT_HALF_BITS = 28        # 14 us at 1 Mbps
IDLE_HALF_BITS = 2            # gap between messages


@dataclass
class RT:
    addr: int
    alive: bool = True
    data: dict = field(default_factory=dict)   # subaddr -> list of 16-bit words
    status: int = 0x0000

    def payload(self, subaddr: int, count: int) -> list:
        words = self.data.get(subaddr, [0] * count)
        return [int(w) & 0xFFFF for w in words[:count]]


class BM:
    """Passive bus monitor: logs every waveform with its source."""

    def __init__(self):
        self.log = []          # (src, kind, bits16)

    def sniff(self, src: str, levels: list):
        kind, bits16 = decode_word(levels)
        self.log.append((src, kind, bits16))


class BC:
    """Primary bus controller: runs a cyclic schedule of messages."""

    def __init__(self, bus: "Bus"):
        self.bus = bus
        self.faults = []       # RT addrs that timed out twice

    def run_message(self, addr: int, subaddr: int, count: int, tr: int,
                    payload=None) -> list:
        """One message: cmd word, then data words (BC->RT: payload,
        RT->BC: RT sensor data), then RT status word.  Returns events."""
        ev = []
        cmd_bits = pack_cmd(addr, tr, subaddr, count)
        cmd_wave = encode_word("cmd", cmd_bits)
        self.bus.bm.sniff("BC", cmd_wave)
        ev.append({"ev": "cmd", "src": "BC", "addr": addr, "tr": tr,
                   "subaddr": subaddr, "count": count,
                   "fields": unpack_cmd(cmd_bits)})
        self.bus.idle()

        rt = self.bus.rts.get(addr)
        if tr == 1 and (rt is None or not rt.alive):
            # RT->BC message to a dead/missing RT: response timeout
            for attempt in (1, 2):
                ev.append({"ev": "timeout", "addr": addr,
                           "attempt": attempt,
                           "after_half_bits": TIMEOUT_HALF_BITS})
                if attempt == 2:
                    self.faults.append(addr)
                    ev.append({"ev": "fault", "addr": addr})
            return ev

        if tr == 0:
            # BC -> RT: BC transmits count data words, RT answers status
            for w in (payload or [0] * count):
                wave = encode_word("data", [int(b) for b in
                                            format(int(w) & 0xFFFF, "016b")])
                self.bus.bm.sniff("BC", wave)
                ev.append({"ev": "data", "src": "BC", "word": int(w) & 0xFFFF})
                self.bus.idle()
            if rt is not None and rt.alive:
                wave = encode_word("cmd", [int(b) for b in
                                           format(rt.status, "016b")])
                self.bus.bm.sniff(f"RT{addr}", wave)
                ev.append({"ev": "status", "src": f"RT{addr}",
                           "word": rt.status})
        else:
            # RT -> BC: RT transmits count data words, then status
            words = rt.payload(subaddr, count) if rt else []
            for w in words:
                wave = encode_word("data", [int(b) for b in
                                            format(int(w) & 0xFFFF, "016b")])
                self.bus.bm.sniff(f"RT{addr}", wave)
                ev.append({"ev": "data", "src": f"RT{addr}", "word": int(w)})
                self.bus.idle()
            if rt is not None and rt.alive:
                wave = encode_word("cmd", [int(b) for b in
                                           format(rt.status, "016b")])
                self.bus.bm.sniff(f"RT{addr}", wave)
                ev.append({"ev": "status", "src": f"RT{addr}",
                           "word": rt.status})
        self.bus.idle()
        return ev

    def run_schedule(self, messages) -> list:
        """messages: list of (addr, subaddr, count, tr, payload)."""
        events = []
        for m in messages:
            addr, subaddr, count, tr = m[0], m[1], m[2], m[3]
            payload = m[4] if len(m) > 4 else None
            events.extend(self.run_message(addr, subaddr, count, tr,
                                           payload))
        return events


class Bus:
    def __init__(self):
        self.rts: dict[int, RT] = {}
        self.bm = BM()
        self.bc = BC(self)
        self.idle_events = 0

    def add_rt(self, rt: RT):
        self.rts[rt.addr] = rt

    def idle(self):
        self.idle_events += IDLE_HALF_BITS
