"""Small event-driven classical CAN bus model with dominant/recessive arbitration."""
from dataclasses import dataclass
import heapq
from typing import Iterable


@dataclass(frozen=True)
class CanFrame:
    identifier: int
    payload: bytes
    timestamp_ms: int
    source: str

    def __post_init__(self):
        if not 0 <= self.identifier <= 0x1FFFFFFF:
            raise ValueError("CAN identifier must fit the 29-bit extended range")
        if len(self.payload)>8:
            raise ValueError("classic CAN payload cannot exceed 8 bytes")
        if self.timestamp_ms<0:
            raise ValueError("timestamp cannot be negative")

    def hex_payload(self):
        return self.payload.hex().upper()


@dataclass(frozen=True)
class Ecu:
    name: str
    identifier: int
    period_ms: int
    payload_factory: object
    phase_ms: int=0

    def __post_init__(self):
        if self.period_ms<=0 or self.phase_ms<0:
            raise ValueError("period must be positive and phase nonnegative")


def _bits(value:int,width:int):
    return [(value >> shift)&1 for shift in range(width-1,-1,-1)]


def encode_frame_bits(frame:CanFrame) -> list[int]:
    """Stuffed start/arbitration/control/data/CRC/ACK/EOF bit sequence.

    CRC-15/CAN polynomial 0x4599, initialized to zero. The model emits an
    ACK slot recessive (bus receiver may dominate it); arbitration fields use
    standard dominant-zero semantics. Extended identifier layout is included.
    """
    extended=frame.identifier>0x7FF
    bits=[0]
    if extended:
        base=(frame.identifier>>18)&0x7FF
        ext=frame.identifier&0x3FFFF
        bits += _bits(base,11)+[1,1]+_bits(ext,18)+[0]
    else:
        bits += _bits(frame.identifier,11)+[0,0]
    bits += _bits(len(frame.payload),4)
    for byte in frame.payload: bits+=_bits(byte,8)
    crc=0
    for bit in bits:
        feedback=((crc>>14)&1)^bit
        crc=(crc<<1)&0x7FFF
        if feedback: crc ^= 0x4599
    bits += _bits(crc,15)
    # CAN bit stuffing from SOF through CRC sequence.
    stuffed=[]; last=None; run=0
    for bit in bits:
        stuffed.append(bit)
        if bit==last: run+=1
        else: last=bit; run=1
        if run==5:
            stuffed.append(1-bit); last=1-bit; run=1
    return stuffed+[1,1,1]+[1]*7


def _physical_duration_bits(frame):
    return len(encode_frame_bits(frame))


def simulate_bus(ecus:Iterable[Ecu],duration_ms:int,bitrate_bps:int=500_000,
                 error_injections:dict|None=None, max_retries:int=3):
    """Schedule periodic ECU frames; simultaneous starts arbitrate by ID.

    Returns chronologically serialized frame records. A winning frame occupies
    its stuffed on-wire length; losing ECUs retry immediately after the winner.
    Injected errors map (ecu_name, nominal_timestamp_ms) to an error label.
    """
    if duration_ms<=0 or bitrate_bps<=0 or max_retries<0: raise ValueError("duration/bitrate must be positive and retries nonnegative")
    errors=error_injections or {}
    pending=[]
    for ecu in ecus:
        tick=ecu.phase_ms
        while tick<duration_ms:
            payload=ecu.payload_factory(tick)
            frame=CanFrame(ecu.identifier,bytes(payload),tick,ecu.name)
            heapq.heappush(pending,(tick,ecu.identifier,ecu.name,frame,ecu,0))
            tick+=ecu.period_ms
    output=[]; bus_free=0
    while pending:
        due=pending[0][0]
        contenders=[]
        while pending and pending[0][0]<=max(due,bus_free):
            contenders.append(heapq.heappop(pending))
        contenders.sort(key=lambda item:(item[1],item[2]))
        winner=contenders[0]
        frame=winner[3]
        duration=max(1,round(_physical_duration_bits(frame)*1000/bitrate_bps))
        error=errors.get((frame.source,frame.timestamp_ms))
        output.append({"start_ms":max(due,bus_free),"source":frame.source,"identifier":frame.identifier,
                       "payload_hex":frame.hex_payload(),"bit_count":_physical_duration_bits(frame),
                       "end_ms":max(due,bus_free)+duration,"status":"error" if error else "ok",
                       "error":error,"arbitration_losers":[item[2] for item in contenders[1:]],
                       "retry_count":winner[5]})
        bus_free=max(due,bus_free)+duration
        for loser in contenders[1:]:
            original=loser[3]
            # A collision loser retries once the bus is available, bounded to
            # prevent pathological configurations from causing infinite churn.
            retry_count=loser[5]+1
            if retry_count<=max_retries:
                retry=CanFrame(original.identifier,original.payload,bus_free,original.source)
                heapq.heappush(pending,(bus_free,loser[1],loser[2],retry,loser[4],retry_count))
    return output
