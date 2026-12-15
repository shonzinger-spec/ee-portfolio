"""Synthetic active anti-islanding response model and persistence relay."""
from __future__ import annotations
from dataclasses import dataclass
import math
import numpy as np

@dataclass(frozen=True)
class Config:
    sample_period_s: float = 0.01
    nominal_frequency_hz: float = 60.0
    dither_frequency_hz: float = 2.0
    frequency_shift_amplitude_hz: float = 0.04
    reactive_dither_pu: float = 0.02
    response_window_s: float = 0.5
    response_gain_trip: float = 0.5
    minimum_frequency_dither_rms_hz: float = 0.001
    minimum_reactive_dither_rms_pu: float = 0.001
    response_persistence_s: float = 0.10
    passive_frequency_limit_hz: float = 0.5
    passive_voltage_min_pu: float = 0.88
    passive_voltage_max_pu: float = 1.10
    passive_persistence_s: float = 0.10
    plant_time_constant_s: float = 0.08

    def validate(self):
        vals=(self.sample_period_s,self.nominal_frequency_hz,self.dither_frequency_hz,
              self.frequency_shift_amplitude_hz,self.reactive_dither_pu,self.response_window_s,
              self.response_gain_trip,self.minimum_frequency_dither_rms_hz,self.minimum_reactive_dither_rms_pu,
              self.response_persistence_s,self.passive_frequency_limit_hz,
              self.passive_voltage_min_pu,self.passive_voltage_max_pu,self.passive_persistence_s,
              self.plant_time_constant_s)
        if not all(math.isfinite(x) and x>0 for x in vals): raise ValueError("relay settings must be positive and finite")
        if self.passive_voltage_min_pu>=self.passive_voltage_max_pu: raise ValueError("invalid voltage window")
        if self.dither_frequency_hz>=0.5/self.sample_period_s: raise ValueError("dither must be below Nyquist frequency")

def simulate_case(island: bool,duration_s: float=4.0,config: Config=Config(),seed: int=1,
                  frequency_noise_hz: float=.005,voltage_noise_pu: float=.001):
    config.validate()
    if duration_s<=0 or frequency_noise_hz<0 or voltage_noise_pu<0: raise ValueError("duration/noise settings invalid")
    n=int(round(duration_s/config.sample_period_s));t=np.arange(n)*config.sample_period_s
    phase=2*np.pi*config.dither_frequency_hz*t
    f_dither=config.frequency_shift_amplitude_hz*np.sin(phase)
    q_dither=config.reactive_dither_pu*np.cos(phase)
    # Reduced-order grid stiffness contrast: a connected grid suppresses the dither response;
    # a matched local RLC island follows the active-frequency and reactive-power perturbations.
    gain_f,gain_q=(1.35,1.8) if island else (.025,.04)
    target=gain_f*f_dither+gain_q*q_dither
    response=np.zeros(n);alpha=config.sample_period_s/(config.plant_time_constant_s+config.sample_period_s)
    rng=np.random.default_rng(seed)
    for k in range(1,n): response[k]=response[k-1]+alpha*(target[k]-response[k-1])
    frequency=config.nominal_frequency_hz+response+rng.normal(0,frequency_noise_hz,n)
    # The matched load keeps passive voltage/frequency shifts inside normal thresholds.
    voltage=1.0+(0.015*q_dither if island else 0.01*q_dither)+rng.normal(0,voltage_noise_pu,n)
    return {"time_s":t,"frequency_hz":frequency,"voltage_pu":voltage,
            "frequency_dither_hz":f_dither,"reactive_dither_pu":q_dither,
            "true_island":np.full(n,bool(island))}

def detect_islanding(signals,config: Config=Config()):
    config.validate()
    t=np.asarray(signals["time_s"],float);freq=np.asarray(signals["frequency_hz"],float)
    volt=np.asarray(signals["voltage_pu"],float);fd=np.asarray(signals["frequency_dither_hz"],float);qd=np.asarray(signals["reactive_dither_pu"],float)
    if not (t.ndim==1 and len(t)>0 and all(a.shape==t.shape for a in (freq,volt,fd,qd))): raise ValueError("relay signal vectors must have matching nonzero shapes")
    if not all(np.isfinite(a).all() for a in (t,freq,volt,fd,qd)): raise ValueError("relay inputs must be finite")
    w=max(4,int(round(config.response_window_s/config.sample_period_s)))
    pers=max(1,int(round(config.response_persistence_s/config.sample_period_s)))
    passive_pers=max(1,int(round(config.passive_persistence_s/config.sample_period_s)))
    gain=np.zeros(len(t));trip=np.zeros(len(t),dtype=bool);cause=np.zeros(len(t),dtype=np.int8)
    active_count=passive_count=0;latched=False
    for k in range(len(t)):
        if k+1>=w:
            sl=slice(k+1-w,k+1);x=np.column_stack((fd[sl],qd[sl]));y=freq[sl]-config.nominal_frequency_hz
            if np.std(fd[sl])>=config.minimum_frequency_dither_rms_hz and np.std(qd[sl])>=config.minimum_reactive_dither_rms_pu:
                beta=np.linalg.lstsq(x,y,rcond=None)[0]
                gain[k]=float(np.linalg.norm(beta))
        passive_bad=(abs(freq[k]-config.nominal_frequency_hz)>config.passive_frequency_limit_hz or
                     volt[k]<config.passive_voltage_min_pu or volt[k]>config.passive_voltage_max_pu)
        active_count=active_count+1 if gain[k]>config.response_gain_trip else 0
        passive_count=passive_count+1 if passive_bad else 0
        if not latched and active_count>=pers: latched=True;cause[k]=2
        elif not latched and passive_count>=passive_pers: latched=True;cause[k]=1
        trip[k]=latched
        if latched and k and cause[k]==0:cause[k]=cause[k-1]
    ix=np.flatnonzero(trip)
    return {"response_gain":gain,"trip":trip,"trip_cause":cause,
            "trip_time_s":float(t[ix[0]]) if len(ix) else None}
