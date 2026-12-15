from dataclasses import dataclass
import math
import numpy as np
from scipy.integrate import solve_ivp
from scipy.optimize import brentq

@dataclass(frozen=True)
class Cell:
    vdd_v: float=0.8
    vtn_v: float=0.25
    vtp_abs_v: float=0.25
    beta_n: float=180e-6
    beta_p: float=110e-6
    beta_access: float=130e-6
    node_cap_f: float=1.5e-15
    def validate(self):
        if not math.isfinite(self.vdd_v) or self.vdd_v<=0: raise ValueError('VDD must be positive')
        if any(not math.isfinite(z) or z<=0 for z in (self.vtn_v,self.vtp_abs_v,self.beta_n,self.beta_p,self.beta_access,self.node_cap_f)): raise ValueError('device parameters must be positive')
        if max(self.vtn_v,self.vtp_abs_v)>=self.vdd_v: raise ValueError('threshold must be below VDD')

def ni(vg,vd,vs,beta,vt):
    over=vg-vs-vt; d=max(vd-vs,0)
    if over<=0:return 0.0
    return beta*(over*d-.5*d*d) if d<over else .5*beta*over*over

def pi(vg,vd,vs,beta,vt):
    over=vs-vg-vt; d=max(vs-vd,0)
    if over<=0:return 0.0
    return beta*(over*d-.5*d*d) if d<over else .5*beta*over*over

def access_current(cell,node,bitline,wl):
    if wl<=0:return 0.0
    if bitline>=node:return ni(wl,bitline,node,cell.beta_access,cell.vtn_v)
    return -ni(wl,node,bitline,cell.beta_access,cell.vtn_v)

def inverter_vout(cell,vin,wl=0.0,bitline=0.0):
    def f(vout):return pi(vin,vout,cell.vdd_v,cell.beta_p,cell.vtp_abs_v)-ni(vin,vout,0,cell.beta_n,cell.vtn_v)+access_current(cell,vout,bitline,wl)
    if f(0)*f(cell.vdd_v)>0:return 0.0 if abs(f(0))<abs(f(cell.vdd_v)) else cell.vdd_v
    return float(brentq(f,0,cell.vdd_v))

def vtc(cell,mode='hold',points=301):
    cell.validate()
    if mode not in {'hold','read','write'}:raise ValueError('mode must be hold/read/write')
    wl=0 if mode=='hold' else cell.vdd_v
    bl=cell.vdd_v if mode=='read' else 0
    x=np.linspace(0,cell.vdd_v,points)
    a=np.array([inverter_vout(cell,z,wl,bl) for z in x])
    # A second VTC is computed using the other side's bitline bias and mirrored by caller.
    bl2=cell.vdd_v if mode in {'read','write'} else 0
    b=np.array([inverter_vout(cell,z,wl,bl2) for z in x])
    return x,a,b

def extract_snm(cell,mode='hold',points=301):
    x,a,b=vtc(cell,mode,points)
    mirror=np.interp(x,b[::-1],x[::-1])
    # Seevinck butterfly SNM: rotate by 45 degrees so the diagonals of the inscribed
    # squares become vertical. Curve A is (x, a(x)); curve B is the second VTC with
    # axes swapped, (b(y), y). Along a fixed u=(x-y)/sqrt(2) the two curves are
    # separated by a 45-degree diagonal of length |wA-wB|; the inscribed square's
    # side is that length / sqrt(2). Each lobe's largest square is the max over u of
    # one sign of wA-wB, and the cell SNM is the smaller of the two lobe values
    # (a read-disturbed cell that loses a lobe reports ~0).
    r2=math.sqrt(2.0);v=cell.vdd_v
    ua,wa=(x-a)/r2,(x+a)/r2
    ub,wb=(b-x)/r2,(b+x)/r2
    oa,ob=np.argsort(ua,kind='stable'),np.argsort(ub,kind='stable')
    lo,hi=max(ua.min(),ub.min()),min(ua.max(),ub.max())
    u=np.linspace(lo,hi,4*points)
    diff=np.interp(u,ua[oa],wa[oa])-np.interp(u,ub[ob],wb[ob])
    lobe_pos=max(float(diff.max()),0.0)/r2
    lobe_neg=max(float(-diff.min()),0.0)/r2
    best=min(lobe_pos,lobe_neg)
    return {'mode':mode,'snm_v':best,'snm_over_vdd':best/v,'lobe_snm_v':(lobe_pos,lobe_neg),
            'input_v':x,'vtc_a_v':a,'vtc_b_mirrored_v':mirror}

def simulate(cell,mode='hold',duration_ns=5.0,initial=None):
    cell.validate();v=cell.vdd_v
    if mode not in {'hold','read','write'}:raise ValueError('mode must be hold/read/write')
    wl=0 if mode=='hold' else v
    blq,blb=(v,v) if mode=='read' else ((0,v) if mode=='write' else (0,0))
    start=initial or (v,0.0)
    def rhs(t,s):
      q,qb=np.clip(s,0,v)
      iq=pi(qb,q,v,cell.beta_p,cell.vtp_abs_v)-ni(qb,q,0,cell.beta_n,cell.vtn_v)+access_current(cell,q,blq,wl)
      ib=pi(q,qb,v,cell.beta_p,cell.vtp_abs_v)-ni(q,qb,0,cell.beta_n,cell.vtn_v)+access_current(cell,qb,blb,wl)
      return [iq/cell.node_cap_f,ib/cell.node_cap_f]
    t=np.linspace(0,duration_ns*1e-9,501)
    sol=solve_ivp(rhs,(t[0],t[-1]),start,t_eval=t,rtol=1e-7,atol=1e-10,max_step=(t[-1]-t[0])/100)
    if not sol.success:raise ArithmeticError(sol.message)
    return {'mode':mode,'time_ns':sol.t*1e9,'q_v':sol.y[0],'qb_v':sol.y[1],'final_q_v':float(sol.y[0,-1]),'final_qb_v':float(sol.y[1,-1]),'write_success':bool(mode!='write' or sol.y[0,-1]<v/2)}
