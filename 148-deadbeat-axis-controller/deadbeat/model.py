"""Pole-at-zero state feedback for a quantized double-integrator axis."""

from __future__ import annotations

from dataclasses import dataclass
import json
from pathlib import Path
from typing import Any

import numpy as np


@dataclass(frozen=True)
class Config:
    sample_time_s: float = .01
    acceleration_limit: float = 4.0
    dac_bits: int = 12
    reference_tolerance_m: float = 1e-7
    velocity_tolerance_m_s: float = 1e-6
    duration_s: float = 3.0

    def __post_init__(self):
        if not np.isfinite([self.sample_time_s,self.acceleration_limit,
                            self.reference_tolerance_m,self.velocity_tolerance_m_s,
                            self.duration_s]).all():
            raise ValueError("configuration parameters must be finite")
        if self.sample_time_s<=0 or self.acceleration_limit<=0 or self.duration_s<=0:
            raise ValueError("sample time, acceleration limit, and duration must be positive")
        if self.dac_bits!=int(self.dac_bits) or not 4<=self.dac_bits<=24:
            raise ValueError("DAC resolution must be a whole number from 4 to 24 bits")
        if self.reference_tolerance_m<=0 or self.velocity_tolerance_m_s<=0:
            raise ValueError("tracking tolerances must be positive")

    @property
    def dac_limit_counts(self)->int:
        return 2**(self.dac_bits-1)-1


def state_matrices(cfg:Config)->tuple[np.ndarray,np.ndarray]:
    t=cfg.sample_time_s
    A=np.array([[1.0,t],[0.0,1.0]])
    B=np.array([[.5*t*t],[t]])
    return A,B


def deadbeat_gains(cfg:Config)->np.ndarray:
    """Exact double-integrator state feedback gains for two zero poles."""
    t=cfg.sample_time_s
    return np.array([1.0/(t*t),1.5/t])


def linear_request(position_ref:float,state:np.ndarray,cfg:Config)->float:
    """Acceleration that would reach the reference in two updates with no limit."""
    kp,kv=deadbeat_gains(cfg)
    return float(kp*(position_ref-state[0])-kv*state[1])


def limited_request(position_ref:float,state:np.ndarray,cfg:Config)->float:
    """Discrete time-optimal acceleration within the limit.

    Far from the target it accelerates, then brakes in time to stop there. Close
    in, it is exactly the two-update deadbeat law.
    """
    h=cfg.sample_time_s;limit=cfg.acceleration_limit;d=limit*h*h
    # With z = position - velocity*h/2 the zero-order-hold axis obeys z+ = z + h*velocity,
    # the form for which this switching rule (Han's "fhan") is exact.
    z=state[0]-.5*h*state[1]-position_ref
    step=h*state[1]
    y=z+step
    if abs(y)<=d:
        a=step+y
    else:
        a=step+np.sign(y)*(np.sqrt(d*(d+8*abs(y)))-d)/2
    return float(-limit*np.clip(a/d,-1,1))


def controller_command(position_ref:float,state:np.ndarray,cfg:Config,law:str="time_optimal")->dict[str,float|int|bool]:
    x=np.asarray(state,dtype=float).reshape(-1)
    if x.shape!=(2,) or not np.isfinite(x).all() or not np.isfinite(position_ref):
        raise ValueError("position and [position, velocity] state must be finite")
    raw=linear_request(position_ref,x,cfg)
    if law=="time_optimal":
        wanted=limited_request(position_ref,x,cfg)
    elif law=="linear":
        wanted=raw
    else:
        raise ValueError("law must be time_optimal or linear")
    limit=cfg.dac_limit_counts
    counts=int(np.clip(np.rint(wanted/cfg.acceleration_limit*limit),-limit,limit))
    return {"raw_acceleration":raw,"applied_acceleration":counts/limit*cfg.acceleration_limit,
            "dac_counts":counts,"saturated":abs(raw)>cfg.acceleration_limit}


def _check_segments(cfg:Config,segments:list[dict[str,float]])->None:
    if not segments or segments[0]["start_s"]!=0:
        raise ValueError("reference segments must begin at zero")
    if any(not np.isfinite([seg["start_s"],seg["position_ref_m"]]).all() for seg in segments):
        raise ValueError("segment times and references must be finite")
    if any(a["start_s"]>=b["start_s"] for a,b in zip(segments,segments[1:])):
        raise ValueError("reference segment start times must increase")
    if segments[-1]["start_s"]>=cfg.duration_s:
        raise ValueError("every segment must start before the run ends")


def simulate(cfg:Config,segments:list[dict[str,float]],law:str="time_optimal")->dict[str,Any]:
    """Each row holds the state at its own time and the command applied from then on."""
    _check_segments(cfg,segments)
    steps=int(np.ceil(cfg.duration_s/cfg.sample_time_s-1e-9))
    A,B=state_matrices(cfg)
    starts=[int(np.ceil(seg["start_s"]/cfg.sample_time_s-1e-9)) for seg in segments]
    x=np.zeros(2);rows=[]
    for k in range(steps+1):
        ref=float(segments[int(np.searchsorted(starts,k,side="right"))-1]["position_ref_m"])
        u=controller_command(ref,x,cfg,law)
        rows.append((k*cfg.sample_time_s,ref,x[0],x[1],u["raw_acceleration"],u["applied_acceleration"],
                     u["dac_counts"],int(u["saturated"])))
        x=A@x+B[:,0]*u["applied_acceleration"]
    trace=np.asarray(rows,dtype=float)
    err=trace[:,1]-trace[:,2]
    within=(np.abs(err)<=cfg.reference_tolerance_m) \
        & (np.abs(trace[:,3])<=cfg.velocity_tolerance_m_s)
    moves=[]
    for i,start in enumerate(starts):
        end=starts[i+1] if i+1<len(starts) else steps
        origin=trace[start,2];ref=trace[start,1];size=ref-origin
        past=(trace[start:end+1,2]-ref)*np.sign(size)
        # The row at the next segment's start still shows where this move ended.
        good=(np.abs(trace[start:end+1,2]-ref)<=cfg.reference_tolerance_m) \
            & (np.abs(trace[start:end+1,3])<=cfg.velocity_tolerance_m_s)
        bad=np.flatnonzero(~good)
        settled=0 if not len(bad) else int(bad[-1])+1
        moves.append({"start_s":float(trace[start,0]),"distance_m":float(size),
                      "overshoot_m":float(max(0.0,past.max())),
                      "updates_to_settle":settled if settled<len(good) else None})
    summary={"sample_count":len(trace),"position_rmse_m":float(np.sqrt(np.mean(err**2))),
             "peak_abs_position_error_m":float(np.max(np.abs(err))),
             "final_abs_position_error_m":float(abs(err[-1])),
             "final_abs_velocity_m_s":float(abs(trace[-1,3])),
             "saturated_sample_count":int(np.sum(trace[:,7])),
             "saturation_fraction":float(np.mean(trace[:,7])),
             "samples_within_position_and_velocity_tolerance":int(np.sum(within)),
             "dac_limit_counts":cfg.dac_limit_counts,
             "minimum_steps_ideal_unsaturated":2,"moves":moves}
    return {"trace":trace,"summary":summary}


def load_scenario(path:str|Path)->tuple[str,Config,list[dict[str,float]]]:
    data=json.loads(Path(path).read_text())
    return str(data["name"]),Config(**data.get("config",{})),data["segments"]

