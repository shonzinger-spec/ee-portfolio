import numpy as np
import pytest
from psse.model import Branch,Grid,Measurement,UnobservableError,robust_estimate,wls

def setup_grid():
 return Grid(4,[Branch(0,1,.02,.08),Branch(1,2,.03,.1),Branch(2,3,.025,.09),Branch(0,2,.04,.15),Branch(1,3,.03,.12)])
def rich_measurements(g,true,noise=0):
 rng=np.random.default_rng(1);out=[]
 specs=[('vm',{'bus':i},.002) for i in range(4)]+[('va',{'bus':i},.001) for i in (1,2,3)]
 specs += [(kind,{'bus':i},.01) for i in (1,2,3) for kind in ('pinj','qinj')]
 specs += [('pflow',{'f':0,'t':1},.01),('qflow',{'f':0,'t':1},.01),('pflow',{'f':2,'t':3},.01),('qflow',{'f':2,'t':3},.01)]
 for idx,(kind,keys,sigma) in enumerate(specs):
  src='PMU' if kind in {'vm','va'} else 'SCADA'
  m=Measurement(kind,0,sigma*sigma,source=src,name=f'm{idx}',**keys)
  m=Measurement(m.kind,g.predict(true,m)+rng.normal(0,noise*sigma),m.variance,bus=m.bus,f=m.f,t=m.t,source=m.source,name=m.name);out.append(m)
 return out

def test_exact_noiseless_wls_recovers_voltage_and_angle_state():
 g=setup_grid();v=np.array([1.01,1.0,.985,.98]);th=np.deg2rad([0,-1,-2,-3]);truth=g.pack(v,th);r=wls(g,rich_measurements(g,truth))
 assert np.max(np.abs(r.voltage-v))<1e-6
 assert np.max(np.abs(r.angle_rad-th))<1e-6

def test_robust_wls_rejects_injected_scada_outlier():
 g=setup_grid();truth=g.pack(np.array([1.01,1.0,.985,.98]),np.deg2rad([0,-1,-2,-3]));ms=rich_measurements(g,truth,.2);bad=ms[10];ms[10]=Measurement(bad.kind,bad.value+.4,bad.variance,bad.bus,bad.f,bad.t,bad.source,'injected_bad_p')
 r=robust_estimate(g,ms,threshold=3.5,max_rejections=3)
 assert 'injected_bad_p' in r.rejected
 assert np.max(np.abs(r.voltage-g.unpack(truth)[0]))<.01
 assert np.max(r.normalized_residual)<3.5

def test_sparse_measurements_rejected_as_unobservable():
 g=setup_grid();ms=[Measurement('vm',1.0,.01,bus=i) for i in range(4)]
 with pytest.raises(UnobservableError):wls(g,ms)

def test_invalid_variance_and_disconnected_grid_rejected():
 with pytest.raises(ValueError):wls(setup_grid(),[Measurement('vm',1,0,bus=0)])
 with pytest.raises(ValueError):Grid(3,[Branch(0,1,.1,.1)])
