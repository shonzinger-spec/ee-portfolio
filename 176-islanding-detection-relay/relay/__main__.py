import argparse,json
from pathlib import Path
from .model import Config
from .io import write_outputs

def main():
    p=argparse.ArgumentParser(description="Synthetic active frequency/reactive dither islanding detector")
    p.add_argument("--config",type=Path,default=Path("examples/demo.json"));p.add_argument("--out",type=Path,default=Path("output/demo"));a=p.parse_args()
    raw=json.loads(a.config.read_text());duration=raw.pop("duration_s",4.0);seed=raw.pop("seed",176);separation=raw.pop("separation_s",1.5)
    print(json.dumps(write_outputs(Config(**raw),duration,a.out,seed,separation),indent=2))
if __name__=="__main__":main()
