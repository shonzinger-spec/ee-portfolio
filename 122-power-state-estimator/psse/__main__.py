import argparse,json
from pathlib import Path
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np
from .model import Branch,Grid,Measurement,robust_estimate

def main():
 p=argparse.ArgumentParser(description='Mixed SCADA/PMU AC WLS state estimator');p.add_argument('--input',type=Path,default=Path(__file__).resolve().parent.parent/'examples/grid.json');p.add_argument('--output',type=Path,default=Path('output'));a=p.parse_args();cfg=json.loads(a.input.read_text());grid=Grid(len(cfg['true_vm']),[Branch(**x) for x in cfg['branches']],cfg.get('reference',0));truth=grid.pack(np.array(cfg['true_vm'],float),np.deg2rad(cfg['true_va_deg']));rng=np.random.default_rng(cfg.get('seed',0));meas=[]
 for spec in cfg['measurements']:
  m=Measurement(spec['kind'],0.0,spec['sigma']**2,bus=spec.get('bus'),f=spec.get('f'),t=spec.get('t'),source=spec['source'],name=spec['name']);value=grid.predict(truth,m)+rng.normal(0,spec['sigma']);bad=cfg.get('bad_data',{});value+=bad.get('offset',0) if m.name==bad.get('name') else 0;meas.append(Measurement(m.kind,value,m.variance,m.bus,m.f,m.t,m.source,m.name))
 result=robust_estimate(grid,meas);a.output.mkdir(parents=True,exist_ok=True);vm_err=result.voltage-np.array(cfg['true_vm']);va_err=np.rad2deg(result.angle_rad-np.deg2rad(cfg['true_va_deg']))
 summary={'measurement_count':len(meas),'used_measurements':len(result.measurements),'rejected_measurements':result.rejected,'iterations':result.iterations,'max_normalized_residual':float(np.max(result.normalized_residual)),'voltage_pu':result.voltage.tolist(),'angle_deg':np.rad2deg(result.angle_rad).tolist(),'max_abs_voltage_error_pu':float(np.max(np.abs(vm_err))),'max_abs_angle_error_deg':float(np.max(np.abs(va_err))),'measurement_sources':{'SCADA':sum(m.source=='SCADA' for m in result.measurements),'PMU':sum(m.source=='PMU' for m in result.measurements)}}
 (a.output/'summary.json').write_text(json.dumps(summary,indent=2)+'\n');(a.output/'residuals.csv').write_text('name,source,kind,residual,normalized_residual\n'+''.join(f'{m.name},{m.source},{m.kind},{r:.9g},{nr:.6g}\n' for m,r,nr in zip(result.measurements,result.residual,result.normalized_residual)))
 fig,axs=plt.subplots(2,1,figsize=(8,7));b=np.arange(grid.n);axs[0].plot(b,cfg['true_vm'],'o-',label='true');axs[0].plot(b,result.voltage,'s--',label='estimated');axs[0].set(ylabel='Voltage (pu)',title='WLS state estimate');axs[0].legend();axs[0].grid(alpha=.3);axs[1].bar([m.name for m in result.measurements],result.normalized_residual);axs[1].axhline(3,color='r',ls='--',label='bad-data threshold');axs[1].tick_params(axis='x',rotation=70);axs[1].set(ylabel='Normalized residual');axs[1].legend();axs[1].grid(axis='y',alpha=.3);fig.tight_layout();fig.savefig(a.output/'estimate.png',dpi=150);plt.close(fig);print(json.dumps(summary,indent=2))
if __name__=='__main__':main()
