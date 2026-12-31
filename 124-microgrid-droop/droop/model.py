from __future__ import annotations
from dataclasses import dataclass
import math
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
        if not all(math.isfinite(v) for v in vars(self).values() if not isinstance(v,str)):raise ValueError('every generator setting must be finite')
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
    # Protection disconnects the bus when either leaves its range.
    trip_low_hz:float=57.0
    trip_high_hz:float=63.0
    trip_low_v_pu:float=0.80
    trip_high_v_pu:float=1.20
    def validate(self):
        if not all(math.isfinite(v) for k,v in vars(self).items() if k!='generators'):raise ValueError('every system setting must be finite')
        if not(self.trip_low_hz<self.nominal_hz<self.trip_high_hz and self.trip_low_v_pu<self.nominal_v_pu<self.trip_high_v_pu):raise ValueError('trip limits must surround the nominal values')
        if not self.generators or len({g.name for g in self.generators})!=len(self.generators):raise ValueError('generators must be nonempty and uniquely named')
        for g in self.generators:g.validate()
        if min(self.nominal_hz,self.nominal_v_pu,self.inertia_mw_s_per_hz,self.tau_voltage_s)<=0 or self.damping_mw_per_hz<0 or self.q_to_v_pu_per_mvar<0:raise ValueError('invalid system parameters')
        if abs(sum(g.p_ref_mw for g in self.generators)-self.base_load_mw)>1e-6:raise ValueError('active-power references must balance base load')
        if abs(sum(g.q_ref_mvar for g in self.generators)-self.base_load_mvar)>1e-6:raise ValueError('reactive-power references must balance base load')

def simulate(grid:Microgrid,steps:tuple[LoadStep,...],duration_s:float=10.0,dt_s:float=0.01):
    """Integrate the bus and generators. After a protection trip every output is zero."""
    grid.validate()
    if not(math.isfinite(duration_s) and math.isfinite(dt_s)) or duration_s<=0 or dt_s<=0:raise ValueError('duration and time step must be positive')
    ordered=sorted(steps,key=lambda s:s.time_s)
    if not all(math.isfinite(v) for s in ordered for v in vars(s).values()):raise ValueError('load steps must be finite')
    if any(s.time_s<0 or s.time_s>=duration_s for s in ordered):raise ValueError('load steps must occur within simulation')
    if any(a.time_s==b.time_s for a,b in zip(ordered,ordered[1:])):raise ValueError('load steps must have unique times')
    gens=grid.generators;n=len(gens)
    column=lambda name:np.array([getattr(g,name) for g in gens],float)
    p_ref,q_ref,mp,nq,tau_p,tau_q=map(column,('p_ref_mw','q_ref_mvar','mp_hz_per_mw','nq_v_per_mvar','tau_p_s','tau_q_s'))
    p_lim=column('p_min_mw'),column('p_max_mw');q_lim=column('q_min_mvar'),column('q_max_mvar')
    p_droop=lambda freq:p_ref-(freq-grid.nominal_hz)/mp
    q_droop=lambda volt:q_ref-(volt-grid.nominal_v_pu)/nq
    y=np.r_[p_ref,q_ref,grid.nominal_hz,grid.nominal_v_pu]
    boundaries=[0.0]+[s.time_s for s in ordered if s.time_s>0]+[duration_s]
    changes={s.time_s:s for s in ordered}
    load_p,load_q=grid.base_load_mw,grid.base_load_mvar
    times=[];states=[];loads=[];trip_time=trip_reason=None
    limits=(('underfrequency',lambda t,y:y[-2]-grid.trip_low_hz),('overfrequency',lambda t,y:grid.trip_high_hz-y[-2]),
            ('undervoltage',lambda t,y:y[-1]-grid.trip_low_v_pu),('overvoltage',lambda t,y:grid.trip_high_v_pu-y[-1]))
    events=[function for _,function in limits]
    for event in events:event.terminal=True;event.direction=-1
    for start,end in zip(boundaries,boundaries[1:]):
        if start in changes:load_p+=changes[start].delta_p_mw;load_q+=changes[start].delta_q_mvar
        t_eval=np.linspace(start,end,max(2,int(np.ceil((end-start)/dt_s-1e-9))+1))
        def rhs(t,state):
            p,q,freq,volt=state[:n],state[n:2*n],state[-2],state[-1]
            surplus=p.sum()-load_p-grid.damping_mw_per_hz*(freq-grid.nominal_hz)
            settled_v=grid.nominal_v_pu+grid.q_to_v_pu_per_mvar*(q.sum()-load_q)
            return np.r_[(np.clip(p_droop(freq),*p_lim)-p)/tau_p,(np.clip(q_droop(volt),*q_lim)-q)/tau_q,
                         surplus/grid.inertia_mw_s_per_hz,(settled_v-volt)/grid.tau_voltage_s]
        block=np.zeros((len(t_eval),2*n+2))
        if trip_time is None:
            sol=solve_ivp(rhs,(start,end),y,t_eval=t_eval,events=events,rtol=1e-8,atol=1e-10,max_step=min(dt_s,0.02))
            if not sol.success:raise RuntimeError(sol.message)
            block[:sol.t.size]=sol.y.T
            for (name,_),hit in zip(limits,sol.t_events):
                if hit.size:trip_time,trip_reason=float(hit[0]),name
            y=sol.y[:,-1] if sol.t.size else y
        # The first row of a later block replaces the last one: same instant, new load.
        if times:times.pop();states.pop();loads.pop()
        times.extend(t_eval);states.extend(block);loads.extend([(load_p,load_q)]*len(t_eval))
    arr=np.asarray(states);loads=np.asarray(loads)
    at_limit=[]
    if trip_time is None:
        p_want,q_want=p_droop(arr[-1,-2]),q_droop(arr[-1,-1])
        for i,g in enumerate(gens):
            if not p_lim[0][i]<=p_want[i]<=p_lim[1][i]:at_limit.append(f'{g.name} active power')
            if not q_lim[0][i]<=q_want[i]<=q_lim[1][i]:at_limit.append(f'{g.name} reactive power')
    return {'time_s':np.asarray(times),'p_mw':arr[:,:n],'q_mvar':arr[:,n:2*n],'frequency_hz':arr[:,-2],'voltage_pu':arr[:,-1],
      'load_p_mw':loads[:,0],'load_q_mvar':loads[:,1],'trip_time_s':trip_time,'trip_reason':trip_reason,'at_limit':at_limit,
      'steps':ordered,'generator_names':[g.name for g in gens]}
