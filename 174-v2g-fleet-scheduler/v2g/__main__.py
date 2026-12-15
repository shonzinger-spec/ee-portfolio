import argparse,json
from pathlib import Path
from .examples import synthetic_fleet,synthetic_prices
from .io import write_outputs
from .model import Config

def main():
    p=argparse.ArgumentParser(description="Sparse 24-hour EV fleet charging/V2G optimizer")
    p.add_argument("--config",type=Path,default=Path("examples/demo.json"));p.add_argument("--out",type=Path,default=Path("output/demo"));a=p.parse_args()
    raw=json.loads(a.config.read_text());n=raw.pop("vehicle_count",1000);seed=raw.pop("seed",174);prices=raw.pop("prices_per_kwh",None)
    cfg=Config(**raw);prices=synthetic_prices() if prices is None else prices
    print(json.dumps(write_outputs(prices,synthetic_fleet(n,len(prices),seed),cfg,a.out),indent=2))
if __name__=="__main__":main()
