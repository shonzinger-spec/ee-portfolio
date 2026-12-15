"""Finite-grid robust loop shaping for a synthetic flexible-mode plant."""

from __future__ import annotations

from dataclasses import dataclass
import json
from pathlib import Path
from typing import Any

import numpy as np
from scipy.optimize import differential_evolution
from scipy.signal import TransferFunction, step


@dataclass(frozen=True)
class PlantCase:
    name: str
    gain: float
    mode1_rad_s: float
    mode2_rad_s: float
    damping1: float
    damping2: float

    def __post_init__(self) -> None:
        values=[self.gain,self.mode1_rad_s,self.mode2_rad_s,self.damping1,self.damping2]
        if not np.isfinite(values).all() or min(values[:3])<=0 or min(values[3:])<=0:
            raise ValueError("plant gain, frequencies, and damping must be finite and positive")
        if max(values[3:])>=1:
            raise ValueError("modal damping ratios must be below one")


@dataclass(frozen=True)
class DesignConfig:
    target_bandwidth_rad_s: float = 8.0
    phase_margin_min_deg: float = 45.0
    gain_margin_min_db: float = 6.0
    sensitivity_peak_max: float = 2.0
    frequency_min_rad_s: float = .05
    frequency_max_rad_s: float = 1000.0
    frequency_points: int = 600
    max_iterations: int = 100
    random_seed: int = 144

    def __post_init__(self) -> None:
        if not np.isfinite([self.target_bandwidth_rad_s,self.phase_margin_min_deg,
                            self.gain_margin_min_db,self.sensitivity_peak_max,
                            self.frequency_min_rad_s,self.frequency_max_rad_s]).all():
            raise ValueError("design parameters must be finite")
        if self.target_bandwidth_rad_s <= 0 or self.phase_margin_min_deg <= 0 \
                or self.gain_margin_min_db < 0 or self.sensitivity_peak_max <= 1:
            raise ValueError("invalid bandwidth, margin, or sensitivity target")
        if self.frequency_min_rad_s <= 0 or self.frequency_max_rad_s <= self.frequency_min_rad_s:
            raise ValueError("invalid frequency grid range")
        if self.frequency_points < 100 or self.max_iterations < 1:
            raise ValueError("frequency grid and optimizer iteration count are too small")


@dataclass(frozen=True)
class Controller:
    gain: float
    zero_rad_s: float
    pole_rad_s: float


def uncertain_cases(base: dict[str, float]) -> list[PlantCase]:
    """Nominal plus frequency/gain corners and damping-only variation cases."""
    cases = [PlantCase("nominal", base["gain"], base["mode1_rad_s"], base["mode2_rad_s"],
                       base["damping1"], base["damping2"])]
    corners = [(f1,f2,g) for f1 in (.9,1.1) for f2 in (.9,1.1) for g in (.9,1.1)]
    corners += [(1.0,1.0,1.0) for _ in range(4)]
    for i,(f1,f2,g) in enumerate(corners):
        if i < 8:
            d1,d2=(.8 if f1<1 else 1.2),(.8 if f2<1 else 1.2)
        else:
            d1,d2=((.8, .8),(.8,1.2),(1.2,.8),(1.2,1.2))[i-8]
        cases.append(PlantCase(f"corner_{i+1}",base["gain"]*g,
                               base["mode1_rad_s"]*f1,base["mode2_rad_s"]*f2,
                               base["damping1"]*d1,base["damping2"]*d2))
    return cases


def plant_frequency(case: PlantCase, s: np.ndarray) -> np.ndarray:
    w1, w2 = case.mode1_rad_s, case.mode2_rad_s
    return case.gain * (w1*w1 / (s*s + 2*case.damping1*w1*s + w1*w1)) \
        * (w2*w2 / (s*s + 2*case.damping2*w2*s + w2*w2))


def controller_frequency(controller: Controller, s: np.ndarray) -> np.ndarray:
    if min(controller.gain,controller.zero_rad_s,controller.pole_rad_s) <= 0:
        raise ValueError("controller parameters must be positive")
    return controller.gain*(s+controller.zero_rad_s)/(s*(s+controller.pole_rad_s))


def closed_loop_poles(case: PlantCase, controller: Controller) -> np.ndarray:
    w1,w2=case.mode1_rad_s,case.mode2_rad_s
    plant_den=np.polymul([1,2*case.damping1*w1,w1*w1],[1,2*case.damping2*w2,w2*w2])
    plant_num=np.array([case.gain*w1*w1*w2*w2])
    ctrl_den=np.array([1,controller.pole_rad_s,0])
    ctrl_num=controller.gain*np.array([1,controller.zero_rad_s])
    characteristic=np.polyadd(np.polymul(plant_den,ctrl_den),np.polymul(plant_num,ctrl_num))
    return np.roots(characteristic)


def _crossing_values(w: np.ndarray, magnitude: np.ndarray, phase_deg: np.ndarray,
                     target: float) -> list[tuple[float,float]]:
    values = magnitude-target if target == 1.0 else phase_deg-target
    indices=np.flatnonzero(values[:-1]*values[1:] <= 0)
    found=[]
    for i in indices:
        a,b=values[i],values[i+1]
        frac=0.0 if b==a else float(-a/(b-a))
        logw=np.log(w[i])+frac*(np.log(w[i+1])-np.log(w[i]))
        logmag=np.log(max(magnitude[i],1e-300))+frac*(np.log(max(magnitude[i+1],1e-300))-np.log(max(magnitude[i],1e-300)))
        phase=phase_deg[i]+frac*(phase_deg[i+1]-phase_deg[i])
        found.append((float(np.exp(logw)),float(np.exp(logmag) if target != 1.0 else phase)))
    return found


def case_metrics(case: PlantCase, controller: Controller, cfg: DesignConfig,
                 w: np.ndarray | None = None) -> dict[str, Any]:
    w = np.logspace(np.log10(cfg.frequency_min_rad_s),np.log10(cfg.frequency_max_rad_s),
                    cfg.frequency_points) if w is None else w
    s=1j*w
    loop=plant_frequency(case,s)*controller_frequency(controller,s)
    mag=np.abs(loop)
    phase=np.unwrap(np.angle(loop))*180/np.pi
    unity=_crossing_values(w,mag,phase,1.0)
    phase_cross=_crossing_values(w,mag,phase,-180.0)
    pm=min([180+ph for _,ph in unity],default=-180.0)
    gm=min([-20*np.log10(max(m,1e-300)) for _,m in phase_cross],default=80.0)
    sensitivity=1/(1+loop)
    complementary=loop/(1+loop)
    wb=cfg.target_bandwidth_rad_s
    ws=np.abs((s/wb+1)/(s+wb*.02))
    wt=np.abs((s/(5*wb)+1)/(s/(50*wb)+1))
    wcross=min([f for f,_ in unity],default=0.0)
    poles=closed_loop_poles(case,controller)
    stable=bool(np.max(np.real(poles)) < -1e-7)
    return {
        "case":case.name,"stable":stable,"closed_loop_poles":poles,
        "phase_margin_deg":float(pm),"gain_margin_db":float(gm),
        "sensitivity_peak":float(np.max(np.abs(sensitivity))),
        "weighted_sensitivity_norm_grid":float(np.max(ws*np.abs(sensitivity))),
        "weighted_complementary_norm_grid":float(np.max(wt*np.abs(complementary))),
        "weighted_control_norm_grid":float(np.max(.03*np.abs(controller_frequency(controller,s)*sensitivity))),
        "crossover_rad_s":float(wcross),
    }


def design_controller(base_plant: dict[str,float], cfg: DesignConfig) -> dict[str,Any]:
    cases=uncertain_cases(base_plant)
    w=np.logspace(np.log10(cfg.frequency_min_rad_s),np.log10(cfg.frequency_max_rad_s),cfg.frequency_points)
    cache={}

    def evaluate(log_params):
        K,z,p=10.0**np.asarray(log_params,dtype=float)
        candidate=Controller(float(K),float(z),float(p))
        metrics=[case_metrics(case,candidate,cfg,w) for case in cases]
        if not all(m["stable"] for m in metrics):
            unstable=max(max(0.0,float(np.max(np.real(m["closed_loop_poles"])))) for m in metrics if not m["stable"])
            return 1e3+1e3*unstable
        worst_pm=min(m["phase_margin_deg"] for m in metrics)
        worst_gm=min(m["gain_margin_db"] for m in metrics)
        worst_ms=max(m["sensitivity_peak"] for m in metrics)
        min_wc=min(m["crossover_rad_s"] for m in metrics)
        max_wc=max(m["crossover_rad_s"] for m in metrics)
        norm=max(max(m["weighted_sensitivity_norm_grid"],m["weighted_complementary_norm_grid"],
                     m["weighted_control_norm_grid"]) for m in metrics)
        penalty=0.0
        penalty += 4*max(0,cfg.phase_margin_min_deg-worst_pm)/cfg.phase_margin_min_deg
        penalty += 3*max(0,cfg.gain_margin_min_db-worst_gm)/max(cfg.gain_margin_min_db,1)
        penalty += 3*max(0,worst_ms-cfg.sensitivity_peak_max)/cfg.sensitivity_peak_max
        penalty += 100*max(0,.65*cfg.target_bandwidth_rad_s-min_wc)/cfg.target_bandwidth_rad_s
        penalty += 100*max(0,max_wc-1.5*cfg.target_bandwidth_rad_s)/cfg.target_bandwidth_rad_s
        score=norm+penalty
        cache[tuple(np.round(log_params,10))]=(score,candidate,metrics,norm,penalty)
        return score

    result=differential_evolution(evaluate,[(-1,4),(0,1.7),(1.5,3.2)],seed=cfg.random_seed,
                                  maxiter=cfg.max_iterations,popsize=10,tol=1e-5,
                                  polish=True,workers=1,updating="immediate")
    controller=Controller(*map(float,10.0**result.x))
    metrics=[case_metrics(c,controller,cfg,w) for c in cases]
    worst_pm=min(m["phase_margin_deg"] for m in metrics)
    worst_gm=min(m["gain_margin_db"] for m in metrics)
    worst_ms=max(m["sensitivity_peak"] for m in metrics)
    min_wc=min(m["crossover_rad_s"] for m in metrics)
    max_wc=max(m["crossover_rad_s"] for m in metrics)
    norm=max(max(m["weighted_sensitivity_norm_grid"],m["weighted_complementary_norm_grid"],
                 m["weighted_control_norm_grid"]) for m in metrics)
    passed=all(m["stable"] for m in metrics) and worst_pm>=cfg.phase_margin_min_deg \
        and worst_gm>=cfg.gain_margin_min_db and worst_ms<=cfg.sensitivity_peak_max \
        and min_wc>=.65*cfg.target_bandwidth_rad_s and max_wc<=1.5*cfg.target_bandwidth_rad_s
    return {"controller":controller,"cases":cases,"metrics":metrics,"optimizer_score":float(result.fun),
            "weighted_hinf_proxy_grid":float(norm),"worst_phase_margin_deg":float(worst_pm),
            "worst_gain_margin_db":float(worst_gm),"worst_sensitivity_peak":float(worst_ms),
            "constraints_met":bool(passed),"optimizer_success":bool(result.success),
            "optimizer_message":str(result.message),"frequency_rad_s":w}


def synthetic_step(case: PlantCase, controller: Controller, duration_s: float=15.0,
                   samples: int=2000) -> tuple[np.ndarray,np.ndarray]:
    w1,w2=case.mode1_rad_s,case.mode2_rad_s
    plant_den=np.polymul([1,2*case.damping1*w1,w1*w1],[1,2*case.damping2*w2,w2*w2])
    plant_num=np.array([case.gain*w1*w1*w2*w2])
    ctrl_den=np.array([1,controller.pole_rad_s,0])
    ctrl_num=controller.gain*np.array([1,controller.zero_rad_s])
    closed_den=np.polyadd(np.polymul(plant_den,ctrl_den),np.polymul(plant_num,ctrl_num))
    closed_num=np.polymul(plant_num,ctrl_num)
    system=TransferFunction(closed_num,closed_den)
    t=np.linspace(0,duration_s,samples)
    tout,y=step(system,T=t)
    return tout,y


def load_scenario(path: str | Path) -> tuple[str,dict[str,float],DesignConfig]:
    data=json.loads(Path(path).read_text())
    return str(data["name"]),{k:float(v) for k,v in data["plant"].items()},DesignConfig(**data.get("design",{}))

