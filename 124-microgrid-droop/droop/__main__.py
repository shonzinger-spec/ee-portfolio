import argparse,csv,json
from pathlib import Path
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np
from .model import Generator,LoadStep,Microgrid,simulate

def main():
 p=argparse.ArgumentParser(description='Islanded parallel VSG P-f/Q-V droop model');p.add_argument('--input',type=Path,default=Path(__file__).resolve().parent.parent/'examples/islanded.json');p.add_argument('--output',type=Path,default=Path('output'));a=p.parse_args();c=json.loads(a.input.read_text());g=Microgrid(tuple(Generator(**x) for x in c['generators']),c['base_load_mw'],c['base_load_mvar'],c['nominal_hz'],c['nominal_v_pu'],c['inertia_mw_s_per_hz'],c['damping_mw_per_hz'],c['q_to_v_pu_per_mvar'],c['tau_voltage_s'],**c.get('protection',{}));r=simulate(g,tuple(LoadStep(**x) for x in c['load_steps']),c['duration_s'],c['dt_s']);a.output.mkdir(parents=True,exist_ok=True);names=r['generator_names']
 with (a.output/'timeseries.csv').open('w',newline='') as f:
  w=csv.writer(f);w.writerow(['time_s','frequency_hz','voltage_pu','load_p_mw','load_q_mvar',*[f'p_{n}_mw' for n in names],*[f'q_{n}_mvar' for n in names]])
  for i,t in enumerate(r['time_s']):w.writerow([t,r['frequency_hz'][i],r['voltage_pu'][i],r['load_p_mw'][i],r['load_q_mvar'][i],*r['p_mw'][i],*r['q_mvar'][i]])
 live=slice(None) if r['trip_time_s'] is None else r['time_s']<r['trip_time_s'];endp=float(np.sum(r['p_mw'][-1]));endq=float(np.sum(r['q_mvar'][-1]));summary={'samples':len(r['time_s']),'trip_time_s':r['trip_time_s'],'trip_reason':r['trip_reason'],'generators_at_limit':r['at_limit'],'frequency_nadir_hz':float(np.min(r['frequency_hz'][live])),'frequency_final_hz':float(r['frequency_hz'][-1]),'voltage_min_pu':float(np.min(r['voltage_pu'][live])),'voltage_final_pu':float(r['voltage_pu'][-1]),'generator_p_final_mw':dict(zip(names,r['p_mw'][-1].tolist())),'generator_q_final_mvar':dict(zip(names,r['q_mvar'][-1].tolist())),'active_swing_residual_mw':None if r['trip_reason'] else endp-float(r['load_p_mw'][-1])-g.damping_mw_per_hz*(float(r['frequency_hz'][-1])-g.nominal_hz),'voltage_droop_residual_pu':None if r['trip_reason'] else g.nominal_v_pu+g.q_to_v_pu_per_mvar*(endq-float(r['load_q_mvar'][-1]))-float(r['voltage_pu'][-1]),'assumption':'reduced-order synthetic droop model'};(a.output/'summary.json').write_text(json.dumps(summary,indent=2)+'\n')
 fig,axs=plt.subplots(4,1,figsize=(9,11),sharex=True);axs[0].plot(r['time_s'],r['frequency_hz']);axs[0].set_ylabel('Frequency (Hz)');axs[1].plot(r['time_s'],r['voltage_pu']);axs[1].set_ylabel('Voltage (pu)')
 for j,n in enumerate(names):axs[2].plot(r['time_s'],r['p_mw'][:,j],label=n);axs[3].plot(r['time_s'],r['q_mvar'][:,j],label=n)
 axs[2].set_ylabel('Active power (MW)');axs[3].set_ylabel('Reactive power (Mvar)');axs[3].set_xlabel('Time (s)');axs[2].legend();axs[3].legend();[ax.grid(alpha=.3) for ax in axs];fig.tight_layout();fig.savefig(a.output/'droop_response.png',dpi=150);plt.close(fig);print(json.dumps(summary,indent=2))
if __name__=='__main__':main()
