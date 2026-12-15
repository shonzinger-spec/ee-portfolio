from __future__ import annotations
from dataclasses import dataclass
import numpy as np
from scipy.integrate import solve_ivp

@dataclass(frozen=True)
class Generator:
    name:str
    p_ref_mw:float
    q_ref_mvar:float
    mp_hz_per_mw:float
    nq_v_per_mvar:float
    tau_p_s:float=0.25
    tau_q_s:float=0.35
    p_min_mw:float=0.0
    p_max_mw:float=100.0
    q_min_mvar:float=-100.0
    q_max_mvar:float=100.0
    def validate(self):
        if not self.name or min(self.mp_hz_per_mw,self.nq_v_per_mvar,self.tau_p_s,self.tau_q_s)<=0:raise ValueError('invalid generator droop or time constants')
        if self.p_min_mw>self.p_ref_mw or self.p_ref_mw>self.p_max_mw or self.q_min_mvar>self.q_ref_mvar or self.q_ref_mvar>self.q_max_mvar:raise ValueError('generator reference outside capability limits')

@dataclass(frozen=True)
class LoadStep:
    time_s:float
    delta_p_mw:float
    delta_q_mvar:float

@dataclass(frozen=True)
class Microgrid:
    generators:tuple[Generator,...]
    base_load_mw:float
    base_load_mvar:float
    nominal_hz:float=60.0
    nominal_v_pu:float=1.0
    inertia_mw_s_per_hz:float=12.0
    damping_mw_per_hz:float=2.0
    q_to_v_pu_per_mvar:float=0.01
    tau_voltage_s:float=0.25
    def validate(self):
        if not self.generators or len({g.name for g in self.generators})!=len(self.generators):raise ValueError('generators must be nonempty and uniquely named')
        for g in self.generators:g.validate()
        if min(self.nominal_hz,self.nominal_v_pu,self.inertia_mw_s_per_hz,self.tau_voltage_s)<=0 or self.damping_mw_per_hz<0 or self.q_to_v_pu_per_mvar<0:raise ValueError('invalid system parameters')
        if abs(sum(g.p_ref_mw for g in self.generators)-self.base_load_mw)>1e-6:raise ValueError('active-power references must balance base load')
        if abs(sum(g.q_ref_mvar for g in self.generators)-self.base_load_mvar)>1e-6:raise ValueError('reactive-power references must balance base load')

def simulate(grid:Microgrid,steps:tuple[LoadStep,...],duration_s:float=10.0,dt_s:float=0.01):
    grid.validate()
    if duration_s<=0 or dt_s<=0:raise ValueError('duration and time step must be positive')
    ordered=sorted(steps,key=lambda s:s.time_s)
    if any(s.time_s<0 or s.time_s>=duration_s for s in ordered):raise ValueError('load steps must occur within simulation')
    if any(ordered[i].time_s==ordered[i-1].time_s for i in range(1,len(ordered))):raise ValueError('load steps must have unique times')
    n=len(grid.generators);y=np.r_[[g.p_ref_mw for g in grid.generators],[g.q_ref_mvar for g in grid.generators],grid.nominal_hz,grid.nominal_v_pu]
    boundaries=[0.0]+[s.time_s for s in ordered if s.time_s>0]+[duration_s];times=[];states=[];dp=dq=0.0
    events={s.time_s:s for s in ordered}
    for k,(start,end) in enumerate(zip(boundaries[:-1],boundaries[1:])):
        if start in events:dp+=events[start].delta_p_mw;dq+=events[start].delta_q_mvar
        count=max(2,int(np.ceil((end-start)/dt_s))+1);t_eval=np.linspace(start,end,count)
        def rhs(t,state):
            p=state[:n];q=state[n:2*n];freq=state[-2];volt=state[-1]
            p_cmd=np.array([np.clip(g.p_ref_mw-(freq-grid.nominal_hz)/g.mp_hz_per_mw,g.p_min_mw,g.p_max_mw) for g in grid.generators])
            q_cmd=np.array([np.clip(g.q_ref_mvar-(volt-grid.nominal_v_pu)/g.nq_v_per_mvar,g.q_min_mvar,g.q_max_mvar) for g in grid.generators])
            dpdt=np.array([(p_cmd[i]-p[i])/g.tau_p_s for i,g in enumerate(grid.generators)])
            dqdt=np.array([(q_cmd[i]-q[i])/g.tau_q_s for i,g in enumerate(grid.generators)])
            dfdt=(np.sum(p)-(grid.base_load_mw+dp)-grid.damping_mw_per_hz*(freq-grid.nominal_hz))/grid.inertia_mw_s_per_hz
            dvdt=(grid.nominal_v_pu+grid.q_to_v_pu_per_mvar*(np.sum(q)-(grid.base_load_mvar+dq))-volt)/grid.tau_voltage_s
            return np.r_[dpdt,dqdt,dfdt,dvdt]
        sol=solve_ivp(rhs,(start,end),y,t_eval=t_eval,rtol=1e-8,atol=1e-10,max_step=min(dt_s,0.02))
        if not sol.success:raise RuntimeError(sol.message)
        if times:
            times.extend(sol.t[1:]);states.extend(sol.y.T[1:])
        else:times.extend(sol.t);states.extend(sol.y.T)
        y=sol.y[:,-1]
    arr=np.asarray(states);t=np.asarray(times)
    return {'time_s':t,'p_mw':arr[:,:n],'q_mvar':arr[:,n:2*n],'frequency_hz':arr[:,-2],'voltage_pu':arr[:,-1],
      'load_p_mw':grid.base_load_mw+np.array([sum(s.delta_p_mw for s in ordered if s.time_s<=tt) for tt in t]),
      'load_q_mvar':grid.base_load_mvar+np.array([sum(s.delta_q_mvar for s in ordered if s.time_s<=tt) for tt in t]),
      'steps':ordered,'generator_names':[g.name for g in grid.generators]}
