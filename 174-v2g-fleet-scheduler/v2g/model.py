"""Sparse day-ahead EV fleet V2G linear program."""
from __future__ import annotations
from dataclasses import dataclass
import math
import numpy as np
from scipy.optimize import linprog
from scipy.sparse import coo_matrix

@dataclass(frozen=True)
class Fleet:
    capacity_kwh: np.ndarray
    initial_soc: np.ndarray
    target_soc: np.ndarray
    arrival_hour: np.ndarray
    departure_hour: np.ndarray
    charge_limit_kw: np.ndarray
    discharge_limit_kw: np.ndarray
    health_budget_kwh: np.ndarray

    @property
    def count(self): return len(self.capacity_kwh)

    def validate(self, horizon):
        arrays=(self.initial_soc,self.target_soc,self.arrival_hour,self.departure_hour,
                self.charge_limit_kw,self.discharge_limit_kw,self.health_budget_kwh)
        if self.count<1 or any(np.asarray(a).shape!=(self.count,) for a in arrays):
            raise ValueError("all fleet vectors must have the same nonzero length")
        if not np.isfinite(np.asarray(self.capacity_kwh,dtype=float)).all() or np.any(self.capacity_kwh<=0):
            raise ValueError("battery capacities must be positive and finite")
        if not all(np.isfinite(np.asarray(a,dtype=float)).all() for a in arrays):
            raise ValueError("fleet inputs must be finite")
        if np.any(self.initial_soc<0) or np.any(self.initial_soc>1) or np.any(self.target_soc<0) or np.any(self.target_soc>1):
            raise ValueError("SOC values must lie in [0, 1]")
        if np.any(self.departure_hour<=self.arrival_hour) or np.any(self.arrival_hour<0) or np.any(self.departure_hour>horizon):
            raise ValueError("each vehicle needs a valid positive-length plug-in window")
        if np.any(self.arrival_hour!=np.floor(self.arrival_hour)) or np.any(self.departure_hour!=np.floor(self.departure_hour)):
            raise ValueError("hour indices must be integers")
        if any(np.any(a<0) for a in (self.charge_limit_kw,self.discharge_limit_kw,self.health_budget_kwh)):
            raise ValueError("power and health limits must be non-negative")

@dataclass(frozen=True)
class Config:
    dt_hours: float = 1.0
    charge_efficiency: float = 0.94
    discharge_efficiency: float = 0.94
    degradation_cost_per_kwh: float = 0.01
    import_limit_kw: float = 2000.0
    export_limit_kw: float = 1000.0
    min_soc: float = 0.10
    max_soc: float = 0.95

    def validate(self):
        if not math.isfinite(self.dt_hours) or self.dt_hours<=0: raise ValueError("dt_hours must be positive")
        if not (0<self.charge_efficiency<=1 and 0<self.discharge_efficiency<=1): raise ValueError("efficiencies must be in (0,1]")
        if self.degradation_cost_per_kwh<0 or self.import_limit_kw<0 or self.export_limit_kw<0: raise ValueError("cost and grid limits must be non-negative")
        if not (0<=self.min_soc<self.max_soc<=1): raise ValueError("invalid fleet SOC window")

def _variables(n,t):
    c0=0; d0=n*t; e0=2*n*t
    def ci(i,k): return c0+i*t+k
    def di(i,k): return d0+i*t+k
    def ei(i,k): return e0+i*(t+1)+k
    return ci,di,ei,2*n*t+n*(t+1)

def optimize_fleet(prices_per_kwh, fleet: Fleet, config: Config=Config()):
    """Maximize market margin while meeting each feasible departure SOC and health budget."""
    config.validate(); prices=np.asarray(prices_per_kwh,dtype=float)
    if prices.ndim!=1 or len(prices)<1 or not np.isfinite(prices).all(): raise ValueError("prices must be a finite non-empty vector")
    if np.any(prices<0): raise ValueError("LP scheduler expects non-negative day-ahead prices")
    n,t=fleet.count,len(prices); fleet.validate(t)
    if np.any(fleet.initial_soc<config.min_soc) or np.any(fleet.initial_soc>config.max_soc) or np.any(fleet.target_soc>config.max_soc):
        raise ValueError("initial and target SOC must lie within configured SOC bounds")
    ci,di,ei,nvar=_variables(n,t); dt=config.dt_hours
    objective=np.zeros(nvar); bounds=[(0,None)]*nvar
    for i in range(n):
        cap=float(fleet.capacity_kwh[i])
        for k in range(t):
            objective[ci(i,k)]=(prices[k]+config.degradation_cost_per_kwh)*dt
            objective[di(i,k)]=(-prices[k]+config.degradation_cost_per_kwh)*dt
            connected=fleet.arrival_hour[i]<=k<fleet.departure_hour[i]
            bounds[ci(i,k)]=(0,float(fleet.charge_limit_kw[i]) if connected else 0)
            bounds[di(i,k)]=(0,float(fleet.discharge_limit_kw[i]) if connected else 0)
        for k in range(t+1): bounds[ei(i,k)]=(config.min_soc*cap,config.max_soc*cap)
    er=[];ec=[];ev=[];beq=[];row=0
    for i in range(n):
        er.append(row);ec.append(ei(i,0));ev.append(1.0);beq.append(fleet.initial_soc[i]*fleet.capacity_kwh[i]);row+=1
        for k in range(t):
            for col,val in ((ei(i,k+1),1.0),(ei(i,k),-1.0),(ci(i,k),-config.charge_efficiency*dt),(di(i,k),dt/config.discharge_efficiency)):
                er.append(row);ec.append(col);ev.append(val)
            beq.append(0.0);row+=1
    Aeq=coo_matrix((ev,(er,ec)),shape=(row,nvar)).tocsr(); beq=np.asarray(beq)
    ur=[];uc=[];uv=[];bub=[];row=0
    for i in range(n):
        ur.append(row);uc.append(ei(i,int(fleet.departure_hour[i])));uv.append(-1.0)
        bub.append(-fleet.target_soc[i]*fleet.capacity_kwh[i]);row+=1
        for k in range(t):
            ur.extend((row,row));uc.extend((ci(i,k),di(i,k)));uv.extend((dt,dt))
        bub.append(fleet.health_budget_kwh[i]);row+=1
    for k in range(t):
        for i in range(n):
            ur.append(row);uc.append(ci(i,k));uv.append(1.0)
        bub.append(config.import_limit_kw);row+=1
        for i in range(n):
            ur.append(row);uc.append(di(i,k));uv.append(1.0)
        bub.append(config.export_limit_kw);row+=1
    Aub=coo_matrix((uv,(ur,uc)),shape=(row,nvar)).tocsr();bub=np.asarray(bub)
    result=linprog(objective,A_ub=Aub,b_ub=bub,A_eq=Aeq,b_eq=beq,bounds=bounds,method="highs")
    if not result.success:
        return {"success":False,"status":int(result.status),"message":str(result.message),"prices":prices,
                "charge_kw":None,"discharge_kw":None,"energy_kwh":None}
    x=result.x; charge=np.array([[x[ci(i,k)] for k in range(t)] for i in range(n)])
    discharge=np.array([[x[di(i,k)] for k in range(t)] for i in range(n)])
    energy=np.array([[x[ei(i,k)] for k in range(t+1)] for i in range(n)])
    revenue=float(np.sum((discharge-charge)*prices[None,:])*dt)
    throughput=float(np.sum(charge+discharge)*dt)
    degradation_cost=float(throughput*config.degradation_cost_per_kwh)
    return {"success":True,"status":int(result.status),"message":str(result.message),"prices":prices,
            "charge_kw":charge,"discharge_kw":discharge,"energy_kwh":energy,
            "grid_import_kw":charge.sum(axis=0),"grid_export_kw":discharge.sum(axis=0),
            "market_revenue":revenue,"throughput_kwh":throughput,"degradation_cost":degradation_cost,
            "net_objective":revenue-degradation_cost,"solver_objective":float(-result.fun)}

def immediate_charge_baseline(prices, fleet: Fleet, config: Config=Config()):
    """Earliest-feasible charging baseline with a shared grid import limit."""
    p=np.asarray(prices,dtype=float); n,t=fleet.count,len(p); fleet.validate(t); config.validate()
    charge=np.zeros((n,t)); energy=fleet.initial_soc*fleet.capacity_kwh
    health_used=np.zeros(n)
    grid=np.zeros(t); served=np.ones(n,dtype=bool)
    for i in sorted(range(n),key=lambda j:fleet.departure_hour[j]):
        need=max(0.0,fleet.target_soc[i]*fleet.capacity_kwh[i]-energy[i])
        for k in range(int(fleet.arrival_hour[i]),int(fleet.departure_hour[i])):
            power=min(fleet.charge_limit_kw[i],max(0.0,(need)/(config.charge_efficiency*config.dt_hours)),
                      max(0.0,(config.max_soc*fleet.capacity_kwh[i]-energy[i])/(config.charge_efficiency*config.dt_hours)),
                      max(0.0,(fleet.health_budget_kwh[i]-health_used[i])/config.dt_hours),
                      max(0.0,config.import_limit_kw-grid[k]))
            charge[i,k]=power;grid[k]+=power;added=power*config.charge_efficiency*config.dt_hours
            energy[i]+=added;need-=added;health_used[i]+=power*config.dt_hours
        if need>1e-6: served[i]=False
    cost=float(np.sum(charge*p[None,:])*config.dt_hours)
    throughput=float(np.sum(charge)*config.dt_hours)
    return {"charge_kw":charge,"grid_import_kw":grid,"served":served,
            "market_revenue":-cost,"throughput_kwh":throughput,
            "degradation_cost":throughput*config.degradation_cost_per_kwh}
