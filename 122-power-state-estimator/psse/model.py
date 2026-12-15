from __future__ import annotations
from dataclasses import dataclass
import numpy as np

@dataclass(frozen=True)
class Branch:
    f:int;t:int;r:float;x:float;b:float=0.0
@dataclass(frozen=True)
class Measurement:
    kind:str;value:float;variance:float;bus:int|None=None;f:int|None=None;t:int|None=None;source:str='SCADA';name:str=''
@dataclass
class Estimate:
    voltage:np.ndarray
    angle_rad:np.ndarray
    measurements:list[Measurement]
    residual:np.ndarray
    normalized_residual:np.ndarray
    iterations:int
    rejected:list[str]
    covariance:np.ndarray

class UnobservableError(ValueError):pass

class Grid:
    def __init__(self,n_bus:int,branches:list[Branch],reference:int=0):
        if n_bus<2 or not 0<=reference<n_bus:raise ValueError('invalid bus count/reference')
        self.n=n_bus;self.reference=reference;self.branches=branches;self.ybus=np.zeros((n_bus,n_bus),dtype=complex);self.yf=[];self.yt=[]
        for br in branches:
            if br.f==br.t or not(0<=br.f<n_bus and 0<=br.t<n_bus) or br.r<=0 or br.x<=0:raise ValueError('invalid branch data')
            ys=1/complex(br.r,br.x);ysh=1j*br.b/2
            yf=np.zeros(n_bus,dtype=complex);yt=np.zeros(n_bus,dtype=complex)
            yf[br.f]=ys+ysh;yf[br.t]=-ys;yt[br.f]=-ys;yt[br.t]=ys+ysh
            self.ybus[br.f,br.f]+=ys+ysh;self.ybus[br.t,br.t]+=ys+ysh;self.ybus[br.f,br.t]-=ys;self.ybus[br.t,br.f]-=ys
            self.yf.append(yf);self.yt.append(yt)
        adjacent=[set() for _ in range(n_bus)]
        for br in branches:adjacent[br.f].add(br.t);adjacent[br.t].add(br.f)
        reached={reference};frontier=[reference]
        while frontier:
            here=frontier.pop()
            for other in adjacent[here]:
                if other not in reached:reached.add(other);frontier.append(other)
        if len(reached)!=n_bus:raise ValueError('network is disconnected')
        self.state_size=2*n_bus-1
        self.angle_buses=[i for i in range(n_bus) if i!=reference]
    def unpack(self,x):
        th=np.zeros(self.n);th[self.angle_buses]=x[:self.n-1];return x[self.n-1:],th
    def pack(self,v,th):return np.r_[th[self.angle_buses],v]
    def predict(self,x,m:Measurement)->float:
        v,th=self.unpack(x);vc=v*np.exp(1j*th)
        if m.kind=='vm':return float(v[m.bus])
        if m.kind=='va':return float(th[m.bus])
        if m.kind in {'pinj','qinj'}:
            s=vc[m.bus]*np.conj(self.ybus[m.bus]@vc);return float(s.real if m.kind=='pinj' else s.imag)
        if m.kind in {'pflow','qflow'}:
            k=self.branches.index(next(b for b in self.branches if b.f==m.f and b.t==m.t))
            sf=vc[m.f]*np.conj(self.yf[k]@vc);return float(sf.real if m.kind=='pflow' else sf.imag)
        raise ValueError('unknown measurement kind')
    def h(self,x,meas):return np.array([self.predict(x,m) for m in meas])
    def jacobian(self,x,meas):
        base=self.h(x,meas);jac=np.empty((len(meas),len(x)))
        for j in range(len(x)):
            step=1e-6 if j<self.n-1 else 1e-6
            xp=x.copy();xm=x.copy();xp[j]+=step;xm[j]-=step
            jac[:,j]=(self.h(xp,meas)-self.h(xm,meas))/(2*step)
        for i,m in enumerate(meas):
            if m.kind=='va':
                jac[i,:]=0
                if m.bus!=self.reference:jac[i,self.angle_buses.index(m.bus)]=1
        return jac

def _residual(z,h,meas):
    r=z-h
    for i,m in enumerate(meas):
        if m.kind=='va':r[i]=(r[i]+np.pi)%(2*np.pi)-np.pi
    return r

def wls(grid:Grid,meas:list[Measurement],initial=None,max_iter=30,tol=1e-8)->Estimate:
    if not meas or any(m.variance<=0 for m in meas):raise ValueError('measurements and positive variances required')
    x=initial.copy() if initial is not None else np.r_[np.zeros(grid.n-1),np.ones(grid.n)]
    z=np.array([m.value for m in meas]);var=np.array([m.variance for m in meas]);iterations=0
    for iterations in range(1,max_iter+1):
        h=grid.h(x,meas);r=_residual(z,h,meas);j=grid.jacobian(x,meas);jw=j/np.sqrt(var)[:,None]
        if np.linalg.matrix_rank(jw,tol=1e-9)<grid.state_size:raise UnobservableError('measurement set does not observe all state variables')
        gain=j.T@(j/var[:,None]);rhs=j.T@(r/var)
        try:dx=np.linalg.solve(gain,rhs)
        except np.linalg.LinAlgError as e:raise UnobservableError('singular WLS gain matrix') from e
        # Backtracking protects the nonlinear iteration from large bad-data steps.
        base_cost=float(np.sum(r*r/var));scale=1.0
        while scale>1/128:
            trial=x+scale*dx;rr=_residual(z,grid.h(trial,meas),meas)
            if float(np.sum(rr*rr/var))<=base_cost+1e-12:break
            scale*=0.5
        x=trial
        if np.linalg.norm(scale*dx,np.inf)<tol:break
    h=grid.h(x,meas);r=_residual(z,h,meas);j=grid.jacobian(x,meas);gain=j.T@(j/var[:,None]);cov=np.linalg.inv(gain)
    residual_cov=var-np.einsum('ij,jk,ik->i',j,cov,j);norm=np.abs(r)/np.sqrt(np.maximum(residual_cov,0.05*var))
    v,th=grid.unpack(x)
    return Estimate(v,th,meas,r,norm,iterations,[],cov)

def robust_estimate(grid:Grid,meas:list[Measurement],threshold:float=3.0,max_rejections:int=3)->Estimate:
    active=list(meas);rejected=[]
    for _ in range(max_rejections+1):
        result=wls(grid,active);result.rejected=rejected.copy();idx=int(np.argmax(result.normalized_residual))
        if result.normalized_residual[idx]<=threshold:return result
        if len(active)-1<grid.state_size:break
        rejected.append(active[idx].name or f'{active[idx].kind}[{idx}]');active.pop(idx)
    result=wls(grid,active);result.rejected=rejected;return result
