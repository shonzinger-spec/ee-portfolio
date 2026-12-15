import argparse,json
from pathlib import Path
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from .model import Arrival,IRQ,NVICConfig,simulate

def main():
 p=argparse.ArgumentParser(description='Cortex-M NVIC priority/preemption simulator');p.add_argument('--input',type=Path,default=Path(__file__).resolve().parent.parent/'examples/scenario.json');p.add_argument('--output',type=Path,default=Path('output'));a=p.parse_args();raw=json.loads(a.input.read_text());irqs={x['name']:IRQ(**x) for x in raw['irqs']};cfg=NVICConfig(irqs,[Arrival(**x) for x in raw['arrivals']],raw['entry_cycles'],raw['tailchain_cycles'],raw['return_cycles'],raw.get('late_arrival_cycles'));r=simulate(cfg);a.output.mkdir(parents=True,exist_ok=True)
 data={'first_service_cycle':r.first_service,'latency_cycles':r.max_latency,'worst_case_latency_cycles':max(r.max_latency.values(),default=0),'preemptions':r.preemptions,'tailchains':r.tailchains,'late_arrivals':r.late_arrivals,'end_cycle':r.end_cycle,'trace':r.trace};(a.output/'trace.json').write_text(json.dumps(data,indent=2)+'\n')
 fig,ax=plt.subplots(figsize=(10,4));colors={n:i for i,n in enumerate(irqs)}
 for e in r.trace:
  if e['event']=='handler_start':ax.scatter(e['cycle'],colors[e['irq']],label=e['irq'])
 ax.set_yticks(list(colors.values()),list(colors));ax.set(xlabel='Core cycle',ylabel='IRQ',title='ISR vector-entry timeline');ax.grid(axis='x',alpha=.3);fig.tight_layout();fig.savefig(a.output/'latency_timeline.png',dpi=160);plt.close(fig);print(json.dumps({k:v for k,v in data.items() if k!='trace'},indent=2))
if __name__=='__main__':main()
