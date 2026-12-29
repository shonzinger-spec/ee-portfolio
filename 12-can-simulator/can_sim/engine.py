"""Small event-driven classical CAN bus model with dominant/recessive arbitration."""
from collections import deque
from dataclasses import dataclass
from typing import Iterable

INTERMISSION_BITS=3


def _check_identifier(identifier:int,extended:bool|None) -> None:
    if not 0 <= identifier <= 0x1FFFFFFF:
        raise ValueError("CAN identifier must fit the 29-bit extended range")
    if extended is False and identifier>0x7FF:
        raise ValueError("standard CAN identifier must fit 11 bits")


@dataclass(frozen=True)
class CanFrame:
    identifier: int
    payload: bytes
    timestamp_ms: int
    source: str
    extended: bool|None=None   # None: extended only when the identifier needs it

    def __post_init__(self):
        _check_identifier(self.identifier,self.extended)
        if len(self.payload)>8:
            raise ValueError("classic CAN payload cannot exceed 8 bytes")
        if self.timestamp_ms<0:
            raise ValueError("timestamp cannot be negative")

    @property
    def is_extended(self) -> bool:
        return self.identifier>0x7FF if self.extended is None else self.extended

    def hex_payload(self):
        return self.payload.hex().upper()


@dataclass(frozen=True)
class Ecu:
    name: str
    identifier: int
    period_ms: int
    payload_factory: object
    phase_ms: int=0
    extended: bool|None=None

    def __post_init__(self):
        _check_identifier(self.identifier,self.extended)
        if self.period_ms<=0 or self.phase_ms<0:
            raise ValueError("period must be positive and phase nonnegative")


def _bits(value:int,width:int):
    return [(value >> shift)&1 for shift in range(width-1,-1,-1)]


def _arbitration_bits(frame:CanFrame) -> list[int]:
    """Identifier through RTR (and IDE for a standard frame): the bits that settle priority."""
    if frame.is_extended:
        base=(frame.identifier>>18)&0x7FF
        ext=frame.identifier&0x3FFFF
        return _bits(base,11)+[1,1]+_bits(ext,18)+[0]     # base, SRR, IDE, extension, RTR
    return _bits(frame.identifier,11)+[0,0]               # identifier, RTR, IDE


def encode_frame_bits(frame:CanFrame) -> list[int]:
    """Stuffed start/arbitration/control/data/CRC/ACK/EOF bit sequence.

    CRC-15/CAN polynomial 0x4599, initialized to zero. The model emits an
    ACK slot recessive (bus receiver may dominate it); arbitration fields use
    standard dominant-zero semantics. The three-bit intermission that follows
    the frame is not included.
    """
    reserved=[0,0] if frame.is_extended else [0]          # r1, r0 or r0
    bits=[0]+_arbitration_bits(frame)+reserved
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


def simulate_bus(ecus:Iterable[Ecu],duration_ms:int,bitrate_bps:int=500_000,
                 error_injections:dict|None=None):
    """Schedule periodic ECU frames; contending frames arbitrate bit by bit.

    Returns chronologically serialized frame records with times in fractional
    milliseconds. A winning frame occupies its stuffed on-wire length and the
    bus stays idle for the three-bit intermission. Losing ECUs contend again at
    the next start of frame until they win, so no released frame is dropped.
    Each ECU sends its own frames in release order.
    Injected errors map (ecu_name, release_timestamp_ms) to an error label.
    """
    if duration_ms<=0 or bitrate_bps<=0: raise ValueError("duration and bitrate must be positive")
    errors=error_injections or {}
    queues={}; priorities={}
    for ecu in ecus:
        if ecu.name in queues: raise ValueError("ECU names must be unique")
        frames=[CanFrame(ecu.identifier,bytes(ecu.payload_factory(tick)),tick,ecu.name,ecu.extended)
                for tick in range(ecu.phase_ms,duration_ms,ecu.period_ms)]
        priority=tuple(_arbitration_bits(CanFrame(ecu.identifier,b"",0,ecu.name,ecu.extended)))
        if priority in priorities.values():
            raise ValueError("two ECUs cannot share an identifier: arbitration could not separate them")
        priorities[ecu.name]=priority
        queues[ecu.name]=deque(frames)
    losses=dict.fromkeys(queues,0)
    output=[]; bus_free=0.0
    while any(queues.values()):
        start=max(bus_free,min(queue[0].timestamp_ms for queue in queues.values() if queue))
        contenders=sorted((name for name,queue in queues.items() if queue and queue[0].timestamp_ms<=start),
                          key=priorities.get)
        winner,losers=contenders[0],contenders[1:]
        frame=queues[winner].popleft()
        bit_count=len(encode_frame_bits(frame))
        end=start+bit_count*1000/bitrate_bps
        error=errors.get((frame.source,frame.timestamp_ms))
        output.append({"start_ms":start,"release_ms":frame.timestamp_ms,"source":frame.source,
                       "identifier":frame.identifier,"payload_hex":frame.hex_payload(),
                       "bit_count":bit_count,"end_ms":end,"status":"error" if error else "ok",
                       "error":error,"arbitration_losers":losers,"retry_count":losses[winner]})
        losses[winner]=0
        for name in losers: losses[name]+=1
        bus_free=end+INTERMISSION_BITS*1000/bitrate_bps
    return output
