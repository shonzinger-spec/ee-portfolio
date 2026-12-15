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
        if not 2<=self.dac_bits<=24:
            raise ValueError("DAC resolution must be between 2 and 24 bits")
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


def controller_command(position_ref:float,state:np.ndarray,cfg:Config)->dict[str,float|int|bool]:
    x=np.asarray(state,dtype=float).reshape(-1)
    if x.shape!=(2,) or not np.isfinite(x).all() or not np.isfinite(position_ref):
        raise ValueError("position and [position, velocity] state must be finite")
    kp,kv=deadbeat_gains(cfg)
    raw=kp*(position_ref-x[0])-kv*x[1]
    saturated=float(np.clip(raw,-cfg.acceleration_limit,cfg.acceleration_limit))
    counts=int(np.rint(saturated/cfg.acceleration_limit*cfg.dac_limit_counts))
    counts=int(np.clip(counts,-cfg.dac_limit_counts,cfg.dac_limit_counts))
    applied=counts/cfg.dac_limit_counts*cfg.acceleration_limit
    return {"raw_acceleration":float(raw),"applied_acceleration":float(applied),
            "dac_counts":counts,"saturated":bool(abs(raw)>cfg.acceleration_limit),
            "kp":float(kp),"kv":float(kv)}


def simulate(cfg:Config,segments:list[dict[str,float]])->dict[str,Any]:
    if not segments or segments[0]["start_s"]!=0:
        raise ValueError("reference segments must begin at zero")
    if any(not np.isfinite([seg["start_s"],seg["position_ref_m"]]).all()
           for seg in segments):
        raise ValueError("segment times and references must be finite")
    if any(segments[i]["start_s"]>=segments[i+1]["start_s"] for i in range(len(segments)-1)):
        raise ValueError("reference segment start times must increase")
    times=np.arange(0,cfg.duration_s,cfg.sample_time_s)
    x=np.zeros(2); seg_index=0; rows=[]
    for k,t in enumerate(times):
        while seg_index+1<len(segments) and t>=segments[seg_index+1]["start_s"]:
            seg_index+=1
        ref=float(segments[seg_index]["position_ref_m"])
        u=controller_command(ref,x,cfg)
        A,B=state_matrices(cfg)
        x=A@x+B[:,0]*u["applied_acceleration"]
        rows.append((t,ref,x[0],x[1],u["raw_acceleration"],u["applied_acceleration"],
                     u["dac_counts"],int(u["saturated"])))
    trace=np.asarray(rows,dtype=float)
    err=trace[:,1]-trace[:,2]
    within=(np.abs(err)<=cfg.reference_tolerance_m) \
        & (np.abs(trace[:,3])<=cfg.velocity_tolerance_m_s)
    summary={"sample_count":len(times),"position_rmse_m":float(np.sqrt(np.mean(err**2))),
             "peak_abs_position_error_m":float(np.max(np.abs(err))),
             "final_abs_position_error_m":float(abs(err[-1])),
             "final_abs_velocity_m_s":float(abs(trace[-1,3])),
             "saturated_sample_count":int(np.sum(trace[:,7])),
             "saturation_fraction":float(np.mean(trace[:,7])),
             "samples_within_position_and_velocity_tolerance":int(np.sum(within)),
             "dac_limit_counts":cfg.dac_limit_counts,
             "minimum_steps_ideal_unsaturated":2}
    return {"trace":trace,"summary":summary}


def load_scenario(path:str|Path)->tuple[str,Config,list[dict[str,float]]]:
    data=json.loads(Path(path).read_text())
    return str(data["name"]),Config(**data.get("config",{})),data["segments"]

