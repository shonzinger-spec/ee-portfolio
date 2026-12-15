"""Gain-scheduled PID control of a dimensionless variable-head pump plant."""

from __future__ import annotations

from dataclasses import dataclass
import json
from pathlib import Path
from typing import Any

import numpy as np


@dataclass(frozen=True)
class Config:
    dt_s: float = .002
    duration_s: float = 18.0
    schedule_points: int = 9
    target_lambda_s: float = .4
    derivative_filter_fraction: float = .08
    antiwindup_gain: float = 4.0
    command_min: float = 0.0
    command_max: float = 1.0
    reference_min: float = .1
    reference_max: float = 1.15

    def __post_init__(self):
        vals=[self.dt_s,self.duration_s,self.target_lambda_s,self.derivative_filter_fraction,
              self.antiwindup_gain,self.command_min,self.command_max,self.reference_min,self.reference_max]
        if not np.isfinite(vals).all():
            raise ValueError("configuration values must be finite")
        if self.dt_s<=0 or self.duration_s<=0 or self.schedule_points<3 or self.target_lambda_s<=0:
            raise ValueError("time, schedule, and tuning values must be positive")
        if not 0<=self.command_min<self.command_max<=1:
            raise ValueError("normalized command bounds must lie within [0, 1]")
        if not 0<self.reference_min<self.reference_max<1.4:
            raise ValueError("reference range must be inside the modeled pump envelope")
        if not 0<self.derivative_filter_fraction<=1 or self.antiwindup_gain<0:
            raise ValueError("invalid derivative filter or anti-windup gain")


@dataclass(frozen=True)
class Schedule:
    reference: np.ndarray
    kp: np.ndarray
    ki: np.ndarray
    kd: np.ndarray
    feedforward: np.ndarray


def static_gain(command: float) -> float:
    return 1.9 - .5 * float(np.clip(command,0,1))


def steady_flow(command: float) -> float:
    u=float(np.clip(command,0,1))
    return static_gain(u)*u


def inverse_steady_flow(reference: float) -> float:
    """Invert y = 1.9 u - 0.5 u^2 on the normalized feasible interval."""
    if not np.isfinite(reference) or reference<0 or reference>1.4:
        raise ValueError("reference is outside the virtual pump's steady-flow range")
    command=(1.9-np.sqrt(max(1.9**2-2*reference,0.0)))/1.0
    if command>1.0+1e-12:
        raise ValueError("reference exceeds maximum pump flow")
    return float(np.clip(command,0,1))


def actuator_time_constant(command: float) -> float:
    u=float(np.clip(command,0,1))
    return .08+.25*u


def flow_time_constant(command: float) -> float:
    u=float(np.clip(command,0,1))
    return .18+1.20*u


def zero_time_constant(command:float)->float:
    """Operating-point-dependent left-half-plane zero time constant."""
    u=float(np.clip(command,0,1))
    return .03+.18*u


def build_schedule(cfg: Config) -> Schedule:
    refs=np.linspace(cfg.reference_min,cfg.reference_max,cfg.schedule_points)
    ff=np.array([inverse_steady_flow(r) for r in refs])
    gains=[]
    for r,u in zip(refs,ff):
        local_gain=1.9-u
        equivalent_tau=actuator_time_constant(u)+flow_time_constant(u)
        kp=equivalent_tau/(local_gain*cfg.target_lambda_s)
        ki=kp/equivalent_tau
        kd=kp*.12*equivalent_tau
        gains.append((kp,ki,kd))
    table=np.asarray(gains)
    return Schedule(refs,table[:,0],table[:,1],table[:,2],ff)


def interpolate_schedule(schedule: Schedule, reference: float) -> tuple[float,float,float,float]:
    if not np.isfinite(reference):
        raise ValueError("reference must be finite")
    if reference<schedule.reference[0] or reference>schedule.reference[-1]:
        raise ValueError("reference is outside the gain schedule")
    return tuple(float(np.interp(reference,schedule.reference,values))
                 for values in (schedule.kp,schedule.ki,schedule.kd,schedule.feedforward))


class PID:
    def __init__(self,cfg:Config,schedule:Schedule,fixed_gains:tuple[float,float,float]|None=None):
        self.cfg=cfg; self.schedule=schedule; self.fixed_gains=fixed_gains
        self.integral=0.0; self.derivative=0.0; self.last_measurement=0.0
        self.last_command=0.0; self.last_reference:float|None=None; self.last_feedforward=0.0

    def step(self,reference:float,measurement:float,dt:float)->dict[str,float]:
        kp,ki,kd,ff=interpolate_schedule(self.schedule,reference)
        if self.fixed_gains is not None:
            kp,ki,kd=self.fixed_gains
            ff=inverse_steady_flow(reference)
        error=reference-measurement
        raw_derivative=(measurement-self.last_measurement)/dt if dt>0 else 0.0
        tf=max(self.cfg.derivative_filter_fraction*max(kd/max(kp,1e-12),dt),dt)
        alpha=dt/(tf+dt)
        self.derivative+=alpha*(raw_derivative-self.derivative)
        if self.last_reference is not None and reference!=self.last_reference and self.fixed_gains is None:
            # Preserve the previous feedback contribution while allowing the
            # new steady-state feed-forward command to take effect immediately.
            self.integral=self.last_command-self.last_feedforward-kp*error+kd*self.derivative
        unsaturated=ff+kp*error+self.integral-kd*self.derivative
        command=float(np.clip(unsaturated,self.cfg.command_min,self.cfg.command_max))
        self.integral+=ki*error*dt+self.cfg.antiwindup_gain*(command-unsaturated)*dt
        self.last_measurement=measurement
        self.last_command=command
        self.last_reference=reference
        self.last_feedforward=ff
        return {"command":command,"unsaturated":float(unsaturated),"kp":kp,"ki":ki,"kd":kd,
                "feedforward":ff,"integral":self.integral,"derivative":self.derivative}


def simulate(cfg:Config,segments:list[dict[str,float]],disturbances:list[dict[str,float]]|None=None,
             fixed_gains:tuple[float,float,float]|None=None)->dict[str,Any]:
    schedule=build_schedule(cfg)
    times=np.arange(0,cfg.duration_s,cfg.dt_s)
    if not segments or segments[0]["start_s"]!=0:
        raise ValueError("reference segments must start at time zero")
    for seg in segments:
        if not cfg.reference_min<=seg["reference"]<=cfg.reference_max:
            raise ValueError("segment reference lies outside gain schedule")
    disturbances=disturbances or []
    pid=PID(cfg,schedule,fixed_gains)
    actuator=0.0; output=0.0; rows=[]
    seg_index=0
    for t in times:
        while seg_index+1<len(segments) and t>=segments[seg_index+1]["start_s"]:
            seg_index+=1
        ref=float(segments[seg_index]["reference"])
        disturbance=sum(float(d["amplitude"]) for d in disturbances
                        if d["start_s"]<=t<d["end_s"])
        control=pid.step(ref,output,cfg.dt_s)
        tau_a=actuator_time_constant(actuator)
        actuator_rate=(control["command"]-actuator)/tau_a
        pump_drive=steady_flow(actuator)+zero_time_constant(actuator)*actuator_rate
        actuator+=cfg.dt_s*actuator_rate
        actuator=float(np.clip(actuator,0,1))
        tau_y=flow_time_constant(actuator)
        output+=cfg.dt_s*(-output+pump_drive+disturbance)/tau_y
        rows.append((t,ref,output,actuator,control["command"],disturbance,
                     control["kp"],control["ki"],control["kd"],control["unsaturated"]))
    a=np.asarray(rows)
    metrics=tracking_metrics(a[:,0],a[:,1],a[:,2],a[:,4],cfg.command_min,cfg.command_max)
    return {"trace":a,"metrics":metrics,"schedule":schedule}


def tracking_metrics(t:np.ndarray,reference:np.ndarray,output:np.ndarray,command:np.ndarray,
                     lower:float=0,upper:float=1)->dict[str,float]:
    error=reference-output
    return {"rmse":float(np.sqrt(np.mean(error**2))),"mae":float(np.mean(np.abs(error))),
            "peak_abs_error":float(np.max(np.abs(error))),
            "command_saturation_fraction":float(np.mean((command<=lower+1e-9)|(command>=upper-1e-9))),
            "final_abs_error":float(abs(error[-1])),"sample_count":int(len(t))}


def load_scenario(path:str|Path)->tuple[str,Config,list[dict[str,float]],list[dict[str,float]]]:
    data=json.loads(Path(path).read_text())
    return str(data["name"]),Config(**data.get("config",{})),data["segments"],data.get("disturbances",[])

