"""Lorenz system with Lyapunov-derived state feedback on the x equation."""

from __future__ import annotations

from dataclasses import dataclass, replace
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
        if len(self.initial_state)!=3:
            raise ValueError("initial state must contain x, y, z")
        scalars=[self.sigma,self.rho,self.beta,self.damping_gain,self.dt_s,
                 self.duration_s,self.control_start_s,*self.initial_state]
        if not np.isfinite(scalars).all():
            raise ValueError("Lorenz and simulation values must be finite")
        if min(self.sigma,self.rho,self.beta,self.damping_gain,self.dt_s,self.duration_s)<=0:
            raise ValueError("Lorenz parameters, gain, timestep, and duration must be positive")
        if not 0<=self.control_start_s<self.duration_s:
            raise ValueError("control start must be within the simulated interval")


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


def _rk4(rhs, state, dt, cfg):
    k1 = rhs(state, cfg)
    k2 = rhs(state + .5 * dt * k1, cfg)
    k3 = rhs(state + .5 * dt * k2, cfg)
    k4 = rhs(state + dt * k3, cfg)
    return state + (dt / 6) * (k1 + 2 * k2 + 2 * k3 + k4)


@dataclass(frozen=True)
class Imperfections:
    """What a real controller would have to live with. The defaults are the ideal case of the proof."""
    control_limit: float = np.inf
    update_interval_s: float = 0.0  # 0: the control follows the state continuously
    sensor_noise: float = 0.0
    true_rho: float | None = None  # rho once the feedback is on; None: as the controller assumes
    seed: int = 150

    def __post_init__(self):
        if not self.control_limit > 0 or not 0 <= self.update_interval_s < np.inf or not 0 <= self.sensor_noise < np.inf:
            raise ValueError("limit must be positive; interval and noise finite and not negative")
        if self.true_rho is not None and not 0 < self.true_rho < np.inf:
            raise ValueError("true_rho must be positive")


def simulate(cfg: Config, real: Imperfections = Imperfections()) -> dict[str, Any]:
    count = int(round(cfg.duration_s / cfg.dt_s)) + 1
    times = np.linspace(0, cfg.duration_s, count)
    dt = float(times[1] - times[0])
    first = int(np.searchsorted(times, cfg.control_start_s - 1e-9 * cfg.duration_s))
    hold = round(real.update_interval_s / dt)
    if abs(hold * dt - real.update_interval_s) > 1e-9:
        raise ValueError("update_interval_s must be a multiple of dt_s")
    changed = cfg if real.true_rho is None else replace(cfg, rho=real.true_rho)
    rng = np.random.default_rng(real.seed)
    state, held, rows = np.asarray(cfg.initial_state, dtype=float), 0.0, []

    def command(q):
        return float(np.clip(control_input(q, cfg), -real.control_limit, real.control_limit))

    for k, t in enumerate(times):
        active = k >= first
        plant = changed if active else cfg
        if active and (not hold or (k - first) % hold == 0):
            held = command(state + rng.normal(0, real.sensor_noise, 3) if real.sensor_noise else state)
        natural = uncontrolled_rhs(state, plant)
        rows.append((t, *state, lyapunov(state), held, int(active), float(state @ natural + state[0] * held)))

        def rhs(q, _):
            rate = uncontrolled_rhs(q, plant)
            if active:
                rate[0] += held if hold or real.sensor_noise else command(q)
            return rate

        state = _rk4(rhs, state, dt, cfg)
        if not np.isfinite(state).all():
            raise FloatingPointError(f"integration became non-finite at t={t:g} s")
    trace = np.asarray(rows, dtype=float)
    on = trace[first:]
    size = np.sqrt(2 * on[:, 4])
    far = np.flatnonzero(size > 0.01 * size[0])
    return {"trace": trace, "summary": {
        "sample_count": count, "control_samples": len(on),
        "lyapunov_at_control_start": float(on[0, 4]), "lyapunov_final": float(on[-1, 4]), "final_state_norm": float(size[-1]),
        "time_to_one_percent_s": None if far[-1] + 1 == len(on) else float(on[far[-1] + 1, 0] - on[0, 0]),
        "late_state_norm": float(size[-len(on) // 10:].max()), "maximum_abs_control": float(np.max(np.abs(on[:, 5]))),
        "max_vdot_during_control": float(np.max(on[:, 7])), "rising_lyapunov_samples": int(np.sum(np.diff(on[:, 4]) > 1e-12))}}


STUDY = {
    "ideal": {}, "control limited to 50": {"control_limit": 50.0}, "control limited to 10": {"control_limit": 10.0},
    "rho 20% higher than assumed": {"true_rho": 33.6}, "rho twice as high as assumed": {"true_rho": 56.0},
    "sensor noise 0.1": {"sensor_noise": 0.1}, "update every 0.01 s": {"update_interval_s": 0.01},
    "update every 0.02 s": {"update_interval_s": 0.02}, "update every 0.05 s": {"update_interval_s": 0.05}}


def robustness(cfg: Config) -> list[dict[str, Any]]:
    """The same start under less than ideal conditions."""
    rows = []
    for name, change in STUDY.items():
        s = simulate(cfg, Imperfections(**change))["summary"]
        rows.append({"case": name, **{k: s[k] for k in ("time_to_one_percent_s", "late_state_norm", "maximum_abs_control", "rising_lyapunov_samples")}})
    return rows


def load_scenario(path:str|Path)->tuple[str,Config]:
    data=json.loads(Path(path).read_text())
    values=dict(data.get("config",{}))
    if "initial_state" in values:
        values["initial_state"]=tuple(values["initial_state"])
    return str(data["name"]),Config(**values)

