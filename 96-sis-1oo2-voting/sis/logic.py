from __future__ import annotations

from collections import deque
from collections.abc import Callable
from dataclasses import dataclass, field
import math


ADC_MAX=4095
PRESSURE_FULL_SCALE_BAR=250.0
# 4-20 mA transmitter loop read by a 12-bit converter with a 24 mA span. An open loop
# reads 0 mA, which is distinguishable from 0 bar (4 mA).
ADC_SPAN_MA=24.0
LOOP_FAULT_LOW_MA=3.6
LOOP_FAULT_HIGH_MA=21.0


def code_to_current(raw_code:int)->float:
    if isinstance(raw_code,bool) or not isinstance(raw_code,int) or not 0<=raw_code<=ADC_MAX:
        raise ValueError("ADC code must be an integer within the 12-bit range")
    return raw_code/ADC_MAX*ADC_SPAN_MA


def code_to_pressure(raw_code:int)->float:
    """Pressure in bar. Slightly outside 0-250 is possible inside the healthy current band."""
    return (code_to_current(raw_code)-4.0)/16.0*PRESSURE_FULL_SCALE_BAR


def pressure_to_code(pressure_bar:float)->int:
    if not math.isfinite(pressure_bar) or not 0<=pressure_bar<=PRESSURE_FULL_SCALE_BAR:
        raise ValueError("pressure must be finite and within the transmitter range")
    current=4.0+pressure_bar/PRESSURE_FULL_SCALE_BAR*16.0
    return int(round(current/ADC_SPAN_MA*ADC_MAX))


def apply_stuck_bit(raw_code:int,bit:int,stuck_value:int)->int:
    if not 0<=raw_code<=ADC_MAX or not 0<=bit<12 or stuck_value not in (0,1):
        raise ValueError("invalid raw code or stuck-bit fault parameters")
    mask=1<<bit
    return (raw_code|mask) if stuck_value else (raw_code&~mask)


def adc_self_test(convert:Callable[[int],int]=lambda code:code)->list[str]:
    """Drive all-zero and all-one patterns through a converter and report bits that do not follow."""
    zeros,ones=convert(0),convert(ADC_MAX)
    faults=[]
    for bit in range(12):
        if (zeros>>bit)&1:
            faults.append(f"ADC_BIT_{bit}_STUCK_AT_1")
        if not (ones>>bit)&1:
            faults.append(f"ADC_BIT_{bit}_STUCK_AT_0")
    return faults


@dataclass(frozen=True)
class VotingConfig:
    trip_pressure_bar:float=180.0
    reset_pressure_bar:float=160.0
    disagreement_limit_bar:float=8.0
    disagreement_samples:int=3
    disagreement_window:int=10

    def validate(self)->None:
        vals=(self.trip_pressure_bar,self.reset_pressure_bar,self.disagreement_limit_bar)
        if not all(math.isfinite(v) for v in vals):
            raise ValueError("voting thresholds must be finite")
        if not (0<=self.reset_pressure_bar<self.trip_pressure_bar<=PRESSURE_FULL_SCALE_BAR):
            raise ValueError("thresholds require 0 <= reset < trip <= ADC full scale")
        if not 0<self.disagreement_limit_bar<PRESSURE_FULL_SCALE_BAR:
            raise ValueError("disagreement limit must be positive and below full scale")
        for value in (self.disagreement_samples,self.disagreement_window):
            if isinstance(value,bool) or not isinstance(value,int):
                raise ValueError("disagreement counts must be integers")
        if not 1<=self.disagreement_samples<=self.disagreement_window:
            raise ValueError("disagreement counts require 1 <= samples <= window")


@dataclass(frozen=True)
class SensorReading:
    channel:str
    raw_code:int


@dataclass(frozen=True)
class VotingResult:
    pressure_a_bar:float|None
    pressure_b_bar:float|None
    disagreement_bar:float|None
    disagreement_count:int
    channel_faults:tuple[str,...]
    trip_request:bool
    trip_output:bool
    trip_latched:bool
    trip_reasons:tuple[str,...]


@dataclass
class VotingLogic:
    config:VotingConfig=field(default_factory=VotingConfig)
    startup_faults:dict[str,list[str]]=field(default_factory=dict)
    trip_latched:bool=True
    trip_reasons:list[str]=field(default_factory=lambda:["POWER_UP"])
    samples:int=0
    ack_released:bool=False

    def __post_init__(self)->None:
        self.config.validate()
        self.recent_disagreements:deque[bool]=deque(maxlen=self.config.disagreement_window)
        self.startup_faults={channel:list(faults) for channel,faults in self.startup_faults.items() if faults}
        if self.startup_faults:
            self._latch(self._startup_reasons())

    @property
    def disagreement_count(self)->int:
        """Disagreeing samples among the most recent `disagreement_window` comparisons."""
        return sum(self.recent_disagreements)

    def _startup_reasons(self)->list[str]:
        return [f"{channel}:{fault}" for channel,faults in self.startup_faults.items() for fault in faults]

    def _latch(self,reasons:list[str])->None:
        self.trip_latched=True
        for reason in reasons:
            if reason not in self.trip_reasons:
                self.trip_reasons.append(reason)

    @staticmethod
    def _decode(reading_a:SensorReading,reading_b:SensorReading)->tuple[list[float|None],list[str]]:
        """Pressures, with None and a named fault for each channel that cannot be used."""
        if reading_a.channel==reading_b.channel or reading_a.channel=="" or reading_b.channel=="":
            raise ValueError("two uniquely named sensor channels are required")
        pressures:list[float|None]=[]; faults=[]
        for reading in (reading_a,reading_b):
            pressure=None
            try:
                current=code_to_current(reading.raw_code)
            except ValueError:
                faults.append(f"{reading.channel}:ADC_CODE_INVALID")
            else:
                if current<=LOOP_FAULT_LOW_MA:
                    faults.append(f"{reading.channel}:LOOP_CURRENT_LOW")
                elif current>=LOOP_FAULT_HIGH_MA:
                    faults.append(f"{reading.channel}:LOOP_CURRENT_HIGH")
                else:
                    pressure=code_to_pressure(reading.raw_code)
            pressures.append(pressure)
        return pressures,faults

    def process(self,reading_a:SensorReading,reading_b:SensorReading)->VotingResult:
        (pa,pb),faults=self._decode(reading_a,reading_b)
        self.samples+=1
        faults.extend(self._startup_reasons())
        disagreement=None
        if pa is not None and pb is not None:
            disagreement=abs(pa-pb)
            self.recent_disagreements.append(disagreement>self.config.disagreement_limit_bar)
            if self.disagreement_count>=self.config.disagreement_samples:
                faults.append("CHANNEL_DISAGREEMENT_PERSISTENT")
        if pa is not None and pa>=self.config.trip_pressure_bar:
            faults.append("CHANNEL_A_HIGH_PRESSURE")
        if pb is not None and pb>=self.config.trip_pressure_bar:
            faults.append("CHANNEL_B_HIGH_PRESSURE")
        # In this demonstration, a not-OK channel or persistent cross-channel fault
        # requests the de-energize-to-trip output, prioritizing simple fail-safe behavior.
        if faults:
            self._latch(faults)
        return VotingResult(pa,pb,disagreement,self.disagreement_count,tuple(faults),
                            bool(faults),self.trip_latched,self.trip_latched,tuple(self.trip_reasons))

    def reset(self,reading_a:SensorReading,reading_b:SensorReading,manual_ack:bool)->bool:
        """Call every sample. Only a new press (released, then pressed) can clear the trip."""
        pressed=manual_ack and self.ack_released
        self.ack_released=not manual_ack
        (pa,pb),faults=self._decode(reading_a,reading_b)
        if not pressed or faults or self.startup_faults:
            return False
        if pa>=self.config.reset_pressure_bar or pb>=self.config.reset_pressure_bar:
            return False
        if abs(pa-pb)>self.config.disagreement_limit_bar:
            return False
        self.trip_latched=False
        self.trip_reasons.clear()
        self.recent_disagreements.clear()
        return True
