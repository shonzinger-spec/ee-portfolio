from __future__ import annotations

from dataclasses import dataclass, field
import math


ADC_MAX=4095
PRESSURE_FULL_SCALE_BAR=250.0


def code_to_pressure(raw_code:int)->float:
    if isinstance(raw_code,bool) or not isinstance(raw_code,int) or not 0<=raw_code<=ADC_MAX:
        raise ValueError("ADC code must be an integer within the 12-bit range")
    return raw_code/ADC_MAX*PRESSURE_FULL_SCALE_BAR


def pressure_to_code(pressure_bar:float)->int:
    if not math.isfinite(pressure_bar) or not 0<=pressure_bar<=PRESSURE_FULL_SCALE_BAR:
        raise ValueError("pressure must be finite and within the configured ADC span")
    return int(round(pressure_bar/PRESSURE_FULL_SCALE_BAR*ADC_MAX))


def apply_stuck_bit(raw_code:int,bit:int,stuck_value:int)->int:
    if not 0<=raw_code<=ADC_MAX or not 0<=bit<12 or stuck_value not in (0,1):
        raise ValueError("invalid raw code or stuck-bit fault parameters")
    mask=1<<bit
    return (raw_code|mask) if stuck_value else (raw_code&~mask)


def adc_self_test(fault_bit:int|None=None,stuck_value:int=0)->list[str]:
    """Simplified internal converter test using all-zero/all-one diagnostic patterns."""
    if fault_bit is None:
        return []
    if not 0<=fault_bit<12 or stuck_value not in (0,1):
        raise ValueError("fault bit must be 0..11 and stuck value must be 0 or 1")
    observed_zero=apply_stuck_bit(0,fault_bit,stuck_value)
    observed_one=apply_stuck_bit(ADC_MAX,fault_bit,stuck_value)
    if ((observed_zero>>fault_bit)&1)==((observed_one>>fault_bit)&1):
        return [f"ADC_BIT_{fault_bit}_STUCK_AT_{stuck_value}"]
    return []


@dataclass(frozen=True)
class VotingConfig:
    trip_pressure_bar:float=180.0
    reset_pressure_bar:float=160.0
    disagreement_limit_bar:float=8.0
    disagreement_samples:int=3

    def validate(self)->None:
        vals=(self.trip_pressure_bar,self.reset_pressure_bar,self.disagreement_limit_bar)
        if not all(math.isfinite(v) for v in vals):
            raise ValueError("voting thresholds must be finite")
        if not (0<=self.reset_pressure_bar<self.trip_pressure_bar<=PRESSURE_FULL_SCALE_BAR):
            raise ValueError("thresholds require 0 <= reset < trip <= ADC full scale")
        if self.disagreement_limit_bar<=0 or self.disagreement_samples<1:
            raise ValueError("disagreement threshold and persistence must be positive")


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
    disagreement_count:int=0
    trip_latched:bool=False
    trip_reasons:list[str]=field(default_factory=list)
    samples:int=0

    def __post_init__(self)->None:
        self.config.validate()
        if self.startup_faults:
            reasons=[f"{channel}:{fault}" for channel,faults in self.startup_faults.items() for fault in faults]
            self._latch(reasons)

    def _latch(self,reasons:list[str])->None:
        self.trip_latched=True
        for reason in reasons:
            if reason not in self.trip_reasons:
                self.trip_reasons.append(reason)

    def process(self,reading_a:SensorReading,reading_b:SensorReading)->VotingResult:
        if reading_a.channel==reading_b.channel or reading_a.channel=="" or reading_b.channel=="":
            raise ValueError("two uniquely named sensor channels are required")
        self.samples+=1
        faults=[]; pa=pb=None
        for reading in (reading_a,reading_b):
            try:
                p=code_to_pressure(reading.raw_code)
                if reading is reading_a: pa=p
                else: pb=p
            except ValueError:
                faults.append(f"{reading.channel}:ADC_CODE_INVALID")
        for channel,items in self.startup_faults.items():
            faults.extend(f"{channel}:{item}" for item in items)
        disagreement=None
        if pa is not None and pb is not None:
            disagreement=abs(pa-pb)
            if disagreement>self.config.disagreement_limit_bar:
                self.disagreement_count+=1
            else:
                self.disagreement_count=0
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
        if not manual_ack:
            return False
        if self.startup_faults:
            return False
        try:
            pa,pb=code_to_pressure(reading_a.raw_code),code_to_pressure(reading_b.raw_code)
        except ValueError:
            return False
        if pa>=self.config.reset_pressure_bar or pb>=self.config.reset_pressure_bar:
            return False
        if abs(pa-pb)>self.config.disagreement_limit_bar:
            return False
        self.trip_latched=False
        self.trip_reasons.clear()
        self.disagreement_count=0
        return True
