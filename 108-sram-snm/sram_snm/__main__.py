import argparse,json
from pathlib import Path
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np
from .model import Cell,extract_snm,simulate

def main():
 p=argparse.ArgumentParser();p.add_argument('--input',type=Path,default=Path(__file__).resolve().parent.parent/'examples/cell.json');p.add_argument('--output',type=Path,default=Path('output'));a=p.parse_args();c=Cell(**json.loads(a.input.read_text()));a.output.mkdir(parents=True,exist_ok=True)
 fig,axs=plt.subplots(1,3,figsize=(15,4.5));report={'vdd_v':c.vdd_v,'modes':{}}
 for ax,mode in zip(axs,['hold','read','write']):
  r=extract_snm(c,mode);report['modes'][mode]={'snm_v':r['snm_v'],'snm_over_vdd':r['snm_over_vdd']};x=r['input_v'];ax.plot(x,r['vtc_a_v'],label='inverter A');ax.plot(x,r['vtc_b_mirrored_v'],label='mirrored inverter B');ax.plot(x,x,color='gray',lw=.7);ax.set(title=f"{mode.title()} butterfly, SNM={r['snm_v']:.3f} V",xlabel='Q (V)',ylabel='Q-bar (V)',xlim=(0,c.vdd_v),ylim=(0,c.vdd_v));ax.grid(alpha=.25);ax.legend()
 fig.tight_layout();fig.savefig(a.output/'butterfly.png',dpi=160);plt.close(fig)
 traces={m:simulate(c,m) for m in ['hold','read','write']};
 f,ax=plt.subplots(figsize=(8,4));
 for mode,r in traces.items():ax.plot(r['time_ns'],r['q_v'],label=f'{mode} Q');ax.plot(r['time_ns'],r['qb_v'],ls='--',label=f'{mode} Q-bar')
 ax.set(xlabel='Time (ns)',ylabel='Storage voltage (V)',title='Coupled-cell transient by operation');ax.grid(alpha=.25);ax.legend(ncol=2);f.tight_layout();f.savefig(a.output/'transients.png',dpi=160);plt.close(f)
 report['write_success']=traces['write']['write_success'];
 vdd_rows=[]
 for supply in [0.55,0.6,0.65,0.7,0.75,0.8]:
  scaled=Cell(**{**c.__dict__,'vdd_v':supply})
  vdd_rows.append({'vdd_v':supply,**{m:extract_snm(scaled,m,151)['snm_v'] for m in ['hold','read']}})
 import csv
 with (a.output/'vdd_sweep.csv').open('w',newline='') as f:
  w=csv.DictWriter(f,fieldnames=list(vdd_rows[0]));w.writeheader();w.writerows(vdd_rows)
 report['vdd_sweep']=vdd_rows
 fig,ax=plt.subplots(figsize=(7,4));ax.plot([r['vdd_v'] for r in vdd_rows],[r['hold'] for r in vdd_rows],marker='o',label='hold');ax.plot([r['vdd_v'] for r in vdd_rows],[r['read'] for r in vdd_rows],marker='s',label='read');ax.set(xlabel='VDD (V)',ylabel='Extracted SNM (V)',title='Illustrative VDD scaling');ax.grid(alpha=.25);ax.legend();fig.tight_layout();fig.savefig(a.output/'snm_vs_vdd.png',dpi=160);plt.close(fig)
 (a.output/'summary.json').write_text(json.dumps(report,indent=2)+'\n');print(json.dumps(report,indent=2))
if __name__=='__main__':main()
