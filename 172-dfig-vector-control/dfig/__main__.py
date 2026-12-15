import argparse,json
from pathlib import Path
import numpy as np
from .model import Config,simulate
from .io import write_outputs

def main():
    p=argparse.ArgumentParser(description="Averaged dq DFIG wind and stator-flux vector-control demo")
    p.add_argument("--config",type=Path,default=Path("examples/demo.json")); p.add_argument("--out",type=Path,default=Path("output/demo")); a=p.parse_args()
    raw=json.loads(a.config.read_text()); dt=raw.get("dt_s",Config.dt_s)
    wind=np.concatenate([np.full(round(s["duration_s"]/dt),s["wind_m_s"]) for s in raw.pop("wind_segments")])
    c=Config(**raw); print(json.dumps(write_outputs(a.out,wind,simulate(wind,c),c.reactive_ref_var),indent=2))
if __name__=="__main__": main()
