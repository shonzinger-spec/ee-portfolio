"""Lorenz system with Lyapunov-derived state feedback on the x equation."""

from __future__ import annotations

from dataclasses import dataclass
import json
from pathlib import Path
from typing import Any

import numpy as np


@dataclass(frozen=True)
class Config:
    sigma: float = 10.0
    rho: float = 28.0
    beta: float = 8.0/3.0
    damping_gain: float = 2.0
    dt_s: float = .001
    duration_s: float = 24.0
    control_start_s: float = 10.0
    initial_state: tuple[float,float,float] = (1.0,1.0,1.0)

    def __post_init__(self):
        scalars=[self.sigma,self.rho,self.beta,self.damping_gain,self.dt_s,
                 self.duration_s,self.control_start_s,*self.initial_state]
        if not np.isfinite(scalars).all():
            raise ValueError("Lorenz and simulation values must be finite")
        if min(self.sigma,self.rho,self.beta,self.damping_gain,self.dt_s,self.duration_s)<=0:
            raise ValueError("Lorenz parameters, gain, timestep, and duration must be positive")
        if not 0<=self.control_start_s<self.duration_s:
            raise ValueError("control start must be within the simulated interval")
        if len(self.initial_state)!=3:
            raise ValueError("initial state must contain x, y, z")


def lyapunov(state:np.ndarray)->float:
    q=np.asarray(state,dtype=float)
    if q.shape!=(3,) or not np.isfinite(q).all():
        raise ValueError("state must be a finite [x,y,z] vector")
    return .5*float(q@q)


def control_input(state:np.ndarray,cfg:Config)->float:
    x,y,z=np.asarray(state,dtype=float)
    return float(-(cfg.sigma+cfg.rho)*y-cfg.damping_gain*x)


def uncontrolled_rhs(state:np.ndarray,cfg:Config)->np.ndarray:
    x,y,z=np.asarray(state,dtype=float)
    return np.array([cfg.sigma*(y-x),x*(cfg.rho-z)-y,x*y-cfg.beta*z])


def controlled_rhs(state:np.ndarray,cfg:Config)->np.ndarray:
    q=np.asarray(state,dtype=float)
    rhs=uncontrolled_rhs(q,cfg)
    rhs[0]+=control_input(q,cfg)
    return rhs


def analytical_lyapunov_derivative(state:np.ndarray,cfg:Config)->float:
    x,y,z=np.asarray(state,dtype=float)
    return float(-(cfg.sigma+cfg.damping_gain)*x*x-y*y-cfg.beta*z*z)


def raw_control_lyapunov_derivative(state:np.ndarray,cfg:Config)->float:
    """Return Vdot under the controlled vector field for independent checking."""
    q=np.asarray(state,dtype=float)
    return float(q@controlled_rhs(q,cfg))


def _rk4(rhs,state,dt,cfg):
    k1=rhs(state,cfg);k2=rhs(state+.5*dt*k1,cfg)
    k3=rhs(state+.5*dt*k2,cfg);k4=rhs(state+dt*k3,cfg)
    return state+(dt/6)*(k1+2*k2+2*k3+k4)


def simulate(cfg:Config)->dict[str,Any]:
    count=int(round(cfg.duration_s/cfg.dt_s))+1
    times=np.linspace(0,cfg.duration_s,count)
    dt=float(times[1]-times[0])
    state=np.asarray(cfg.initial_state,dtype=float)
    rows=[]
    for t in times:
        active=bool(t>=cfg.control_start_s)
        u=control_input(state,cfg) if active else 0.0
        vdot=analytical_lyapunov_derivative(state,cfg) if active else float(state@uncontrolled_rhs(state,cfg))
        rows.append((t,*state,lyapunov(state),u,int(active),vdot))
        rhs=controlled_rhs if active else uncontrolled_rhs
        state=_rk4(rhs,state,dt,cfg)
        if not np.isfinite(state).all():
            raise FloatingPointError(f"integration became non-finite at t={t:g} s")
    trace=np.asarray(rows,dtype=float)
    active=trace[:,6]>.5
    v=trace[:,4]
    summary={"sample_count":len(times),"control_samples":int(active.sum()),
             "lyapunov_at_control_start":float(trace[np.flatnonzero(active)[0],4]),
             "lyapunov_final":float(trace[-1,4]),
             "final_state_norm":float(np.linalg.norm(trace[-1,1:4])),
             "maximum_abs_control":float(np.max(np.abs(trace[active,5]))),
             "max_analytical_vdot_during_control":float(np.max(trace[active,7])),
             "strictly_decreasing_analytical_vdot_samples":int(np.sum(trace[active,7]<0)),
             "controlled_lyapunov_nonincreasing_samples":int(np.sum(np.diff(v[active])<=1e-12))}
    return {"trace":trace,"summary":summary}


def load_scenario(path:str|Path)->tuple[str,Config]:
    data=json.loads(Path(path).read_text())
    values=dict(data.get("config",{}))
    if "initial_state" in values:
        values["initial_state"]=tuple(values["initial_state"])
    return str(data["name"]),Config(**values)

