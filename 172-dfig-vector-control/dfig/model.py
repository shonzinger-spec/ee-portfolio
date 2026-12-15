"""Averaged dq DFIG model with stator-flux-oriented rotor-current control."""
from __future__ import annotations
from dataclasses import dataclass
import math
import numpy as np

@dataclass(frozen=True)
class Config:
    dt_s: float = 1e-4
    frequency_hz: float = 50.0
    grid_line_voltage_v: float = 690.0
    rs_ohm: float = 0.004
    rr_ohm: float = 0.003
    ls_h: float = 0.12
    lr_h: float = 0.12
    lm_h: float = 0.115
    pole_pairs: int = 2
    rated_power_w: float = 2e6
    rotor_current_limit_a: float = 2500.0
    rotor_voltage_limit_v: float = 350.0
    current_kp_s: float = 60.0
    power_kp: float = 0.15
    power_ki_s: float = 8.0
    reactive_ref_var: float = 0.0
    radius_m: float = 40.0
    air_density: float = 1.225
    gearbox_ratio: float = 80.0
    inertia_kg_m2: float = 800.0
    initial_speed_pu: float = 1.0
    rated_mech_power_w: float = 2e6

    def validate(self):
        pos=(self.dt_s,self.frequency_hz,self.grid_line_voltage_v,self.rs_ohm,self.rr_ohm,
             self.ls_h,self.lr_h,self.lm_h,self.rated_power_w,self.rotor_current_limit_a,
             self.rotor_voltage_limit_v,self.radius_m,self.air_density,self.gearbox_ratio,
             self.inertia_kg_m2,self.initial_speed_pu,self.rated_mech_power_w)
        if not all(math.isfinite(x) and x>0 for x in pos): raise ValueError("machine parameters must be positive and finite")
        if self.lm_h**2>=self.ls_h*self.lr_h or self.pole_pairs<1: raise ValueError("inductance matrix must be positive definite and pole pairs positive")

def rotate(x, angle):
    c,s=math.cos(angle),math.sin(angle)
    return np.array([c*x[0]+s*x[1],-s*x[0]+c*x[1]])

def currents_from_flux(psi_s,psi_r,c=Config()):
    det=c.ls_h*c.lr_h-c.lm_h*c.lm_h
    return ((c.lr_h*psi_s-c.lm_h*psi_r)/det,(-c.lm_h*psi_s+c.ls_h*psi_r)/det)

def turbine_power(wind_m_s,omega_gen,c=Config()):
    v=max(0.0,float(wind_m_s))
    if v<=0.1: return 0.0
    tip=c.radius_m*(omega_gen/c.gearbox_ratio)/v
    lam=max(.5,min(20.0,tip)); inv=1.0/(lam+.08)-.035; li=1.0/max(inv,1e-4)
    cp=min(.48,max(0.0,.22*(116/li-5)*math.exp(-12.5/li)))
    return min(c.rated_mech_power_w,.5*c.air_density*math.pi*c.radius_m**2*cp*v**3)

def simulate(wind_m_s, config=Config()):
    config.validate(); wind=np.asarray(wind_m_s,dtype=float)
    if wind.ndim!=1 or len(wind)<2 or not np.isfinite(wind).all() or np.any(wind<0):
        raise ValueError("wind must be a finite non-negative vector with at least two samples")
    c=config; n=len(wind); dt=c.dt_s; ws=2*math.pi*c.frequency_hz; vp=c.grid_line_voltage_v/math.sqrt(3)
    vs=np.array([0.0,vp]); ps=np.array([vp/ws,0.0]); ir_state=np.zeros(2)
    wm=c.initial_speed_pu*ws/c.pole_pairs; pi=qi=0.0
    prev_theta=0.0
    sig=np.zeros((n,16))
    names=("p_export_w","q_export_var","p_ref_w","q_ref_var","speed_rad_s","turbine_power_w",
           "torque_nm","flux_wb","flux_q_wb","ir_d_a","ir_q_a","ir_d_ref_a","ir_q_ref_a",
           "vr_mag_v","voltage_limited","current_limited")
    sigma=c.lr_h-c.lm_h*c.lm_h/c.ls_h; ibase=c.rated_power_w/(1.5*vp)
    for k in range(n):
        theta=math.atan2(ps[1],ps[0]); td=(theta-prev_theta)/dt if k else 0.0
        mag=float(np.linalg.norm(ps)); sigma=c.lr_h-c.lm_h*c.lm_h/c.ls_h
        pr=(c.lm_h/c.ls_h)*ps+sigma*ir_state
        is_,ir=currents_from_flux(ps,pr,c)
        psf,prf,isf,irf,vsf=map(lambda x:rotate(x,theta),(ps,pr,is_,ir,vs))
        pexp=-1.5*float(np.dot(vsf,isf)); qexp=-1.5*float(vsf[1]*isf[0]-vsf[0]*isf[1])
        pref=turbine_power(wind[k],wm,c); qref=c.reactive_ref_var
        vv=max(float(np.dot(vsf,vsf)),1.0); pabs,qabs=-pref,-qref
        isd=(vsf[0]*pabs+vsf[1]*qabs)/(1.5*vv); isq=(vsf[1]*pabs-vsf[0]*qabs)/(1.5*vv)
        ref=np.array([(mag-c.ls_h*isd)/c.lm_h,-c.ls_h*isq/c.lm_h])
        pe=(pref-pexp)/c.rated_power_w; qe=(qref-qexp)/c.rated_power_w
        pi=float(np.clip(pi+pe*dt,-2,2)); qi=float(np.clip(qi+qe*dt,-2,2))
        ref += ibase*np.array([c.power_kp*qe+c.power_ki_s*qi,c.power_kp*pe+c.power_ki_s*pi])
        rmag=float(np.linalg.norm(ref)); current_sat=rmag>c.rotor_current_limit_a
        if current_sat: ref*=c.rotor_current_limit_a/rmag
        err=ref-irf
        dps=np.array([vs[0]-c.rs_ohm*is_[0]+ws*ps[1],vs[1]-c.rs_ohm*is_[1]-ws*ps[0]])
        dpsf=rotate(dps,theta)-td*np.array([-psf[1],psf[0]])
        slip=ws+td-c.pole_pairs*wm; jpr=np.array([-prf[1],prf[0]])
        di=80.0*err
        base_v=c.rr_ohm*irf-slip*jpr+(c.lm_h/c.ls_h)*dpsf
        sigma_di=sigma*di
        v_try=base_v+sigma_di
        vm=float(np.linalg.norm(v_try)); sat=vm>c.rotor_voltage_limit_v
        if sat:
            if np.linalg.norm(base_v)>c.rotor_voltage_limit_v:
                v_try=base_v*c.rotor_voltage_limit_v/np.linalg.norm(base_v)
                di=(v_try-base_v)/sigma
            else:
                lo,hi=0.0,1.0
                for _ in range(24):
                    mid=.5*(lo+hi)
                    if np.linalg.norm(base_v+mid*sigma_di)<=c.rotor_voltage_limit_v: lo=mid
                    else: hi=mid
                di*=lo
                v_try=base_v+sigma*di
            vm=float(np.linalg.norm(v_try))
        vrf=v_try
        irf_next=irf+di*dt
        ir_state=np.array([math.cos(theta)*irf_next[0]-math.sin(theta)*irf_next[1],math.sin(theta)*irf_next[0]+math.cos(theta)*irf_next[1]])
        ps+=dps*dt
        torque=-1.5*c.pole_pairs*(ps[0]*is_[1]-ps[1]*is_[0])
        mech=turbine_power(wind[k],wm,c); tm=mech/max(wm,1.0)
        wm+=((tm-torque)/c.inertia_kg_m2)*dt
        wm=max(.2*ws/c.pole_pairs,min(1.5*ws/c.pole_pairs,wm))
        sig[k]=[pexp,qexp,pref,qref,wm,mech,torque,mag,psf[1],irf[0],irf[1],ref[0],ref[1],vm,float(sat),float(current_sat)]
        prev_theta=theta
    out={name:sig[:,i] for i,name in enumerate(names)}
    out.update(time_s=np.arange(n)*dt,wind_speed_m_s=wind)
    return out
