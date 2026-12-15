from __future__ import annotations

from dataclasses import dataclass
import math

import numpy as np

Q = 1.602176634e-19
KB = 1.380649e-23
HBAR = 1.054571817e-34
M0 = 9.1093837015e-31
EPS0 = 8.8541878128e-12


@dataclass(frozen=True)
class FinFET:
    channel_length_nm: float = 7.0
    fin_height_nm: float = 35.0
    fin_thickness_nm: float = 7.0
    gate_oxide_thickness_nm: float = 1.4
    gate_oxide_k: float = 20.0
    silicon_barrier_ev: float = 0.42
    oxide_barrier_ev: float = 1.5
    oxide_tunnel_mass_ratio: float = 0.5
    threshold_v: float = 0.32
    subthreshold_slope_factor: float = 1.25
    drain_coupling: float = 0.08
    vdd_v: float = 0.7
    temperature_k: float = 300.0
    gate_voltage_v: float = 0.0
    effective_width_um: float = 0.07
    subthreshold_prefactor_a_per_um: float = 2e-5
    gate_tunnel_prefactor_a_per_um2: float = 5e3
    source_drain_prefactor_a_per_um: float = 8e-4

    def validate(self) -> None:
        positive=(self.channel_length_nm,self.fin_height_nm,self.fin_thickness_nm,
          self.gate_oxide_thickness_nm,self.gate_oxide_k,self.silicon_barrier_ev,
          self.oxide_barrier_ev,self.oxide_tunnel_mass_ratio,self.subthreshold_slope_factor,
          self.vdd_v,self.temperature_k,self.effective_width_um,
          self.subthreshold_prefactor_a_per_um,self.gate_tunnel_prefactor_a_per_um2,
          self.source_drain_prefactor_a_per_um)
        if any(not math.isfinite(v) or v<=0 for v in positive):
            raise ValueError("dimensions, temperature, voltages, barriers, and prefactors must be positive")
        if self.channel_length_nm>=10:
            raise ValueError("this profiler is scoped to sub-10-nm channel lengths")
        if not 1<=self.gate_oxide_k<=40 or not 0<=self.drain_coupling<=1:
            raise ValueError("oxide dielectric constant or drain coupling is outside its supported range")
        if self.gate_voltage_v<0 or self.gate_voltage_v>self.vdd_v:
            raise ValueError("gate voltage must be between zero and VDD")


def _wkb_transmission(barrier_ev: np.ndarray, position_m: np.ndarray, mass_ratio: float) -> float:
    # WKB action integrates sqrt(U(x)-E) over the complete barrier path.
    root_barrier=np.sqrt(np.maximum(barrier_ev,0.0))
    action_ev_root_m=float(np.sum((root_barrier[:-1]+root_barrier[1:])*0.5*np.diff(position_m)))
    exponent=2.0*math.sqrt(2.0*mass_ratio*M0*Q)*action_ev_root_m/HBAR
    return math.exp(-min(exponent,745.0))


def leakage_components(device: FinFET) -> dict[str,float]:
    device.validate()
    temp=device.temperature_k
    vt=KB*temp/Q
    vds=device.vdd_v
    weff=device.effective_width_um
    l_m=device.channel_length_nm*1e-9

    # Thermionic subthreshold channel current with DIBL and explicit inverse-length scaling.
    vth_eff=device.threshold_v-device.drain_coupling*vds
    thermal=np.exp(np.clip((device.gate_voltage_v-vth_eff)/(device.subthreshold_slope_factor*vt),-745,100))
    length_factor=7.0/device.channel_length_nm
    sub=device.subthreshold_prefactor_a_per_um*weff*length_factor*thermal*(-math.expm1(-vds/vt))

    # Source-to-drain tunneling through a linearly tilted silicon barrier, integrated by WKB.
    x=np.linspace(0.0,l_m,257)
    barrier=np.maximum(device.silicon_barrier_ev-vds*x/l_m,0.0)
    t_sd=_wkb_transmission(barrier,x,1.0)
    source_drain=device.source_drain_prefactor_a_per_um*weff*t_sd*(vds/0.7)

    # Gate direct tunneling through the high-k barrier, using a trapezoidal-barrier WKB integral.
    tox_m=device.gate_oxide_thickness_nm*1e-9
    tox_x=np.linspace(0.0,tox_m,257)
    oxide_drop=min(vds,device.gate_voltage_v+0.5*vds)
    image_lowering_ev=math.sqrt(Q*(oxide_drop/tox_m)/(4.0*math.pi*EPS0*device.gate_oxide_k))
    oxide_barrier=np.maximum(device.oxide_barrier_ev-image_lowering_ev-oxide_drop*tox_x/tox_m,0.0)
    gate_t=_wkb_transmission(oxide_barrier,tox_x,device.oxide_tunnel_mass_ratio)
    gate_area_um2=(2*device.fin_height_nm+device.fin_thickness_nm)*device.channel_length_nm*1e-6
    gate=device.gate_tunnel_prefactor_a_per_um2*gate_area_um2*gate_t*(max(device.gate_voltage_v,0.05)/0.7)

    return {"subthreshold_a":float(sub),"source_drain_tunneling_a":float(source_drain),
            "gate_direct_tunneling_a":float(gate),"total_leakage_a":float(sub+source_drain+gate),
            "static_power_w":float(device.vdd_v*(sub+source_drain+gate)),
            "effective_threshold_v":float(vth_eff),"sd_wkb_transmission":float(t_sd),
            "gate_wkb_transmission":float(gate_t)}


def sweep(lengths_nm: list[float], temperatures_k: list[float], base: FinFET) -> list[dict]:
    rows=[]
    for length in lengths_nm:
        for temp in temperatures_k:
            device=FinFET(**{**base.__dict__,"channel_length_nm":float(length),"temperature_k":float(temp)})
            rows.append({"channel_length_nm":float(length),"temperature_k":float(temp),**leakage_components(device)})
    return rows
