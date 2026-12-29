"""Disable one classifier rule at a time and require a scenario to be misclassified."""
from pathlib import Path
import sys
from unittest.mock import patch
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from vibration import engine, make_dataset


def scenarios():
    cases=[(name,x,fs,24.0) for name,x,fs in make_dataset(seed=4103)]
    rng=np.random.default_rng(4104); t=np.arange(4096)/2048
    healthy=rng.normal(0,.02,(3,4096)); healthy[0]+=.02*np.sin(2*np.pi*24*t)
    stray=rng.normal(0,.12,(3,4096)); stray[0]+=.85*np.sin(2*np.pi*33*t)
    dead=rng.normal(0,.12,(3,4096)); dead[2]=0
    faster=rng.normal(0,.12,(3,4096)); faster[0]+=.85*np.sin(2*np.pi*36*t)
    return cases+[("normal",healthy,2048.0,24.0),("unknown",stray,2048.0,24.0),
                  ("unknown",dead,2048.0,24.0),("imbalance",faster,2048.0,36.0)]


def errors(cases):
    return sum(engine.classify_window(x,fs,shaft)[0]!=expected for expected,x,fs,shaft in cases)


def main():
    cases=scenarios(); original=engine.extract_features
    without=lambda index:lambda x,fs,shaft:np.where(np.arange(8)==index,0,original(x,fs,shaft))
    mutants=(("tone_limit_removed","TONE_LIMIT_M_S2",0.0),
             ("impact_rule_removed","ENVELOPE_RATIO_LIMIT",np.inf),
             ("impact_rule_always_on","ENVELOPE_RATIO_LIMIT",0.0),
             ("silent_axis_check_removed","MIN_AXIS_RMS_M_S2",0.0),
             ("shaft_speed_ignored","extract_features",lambda x,fs,shaft:original(x,fs,24.0)),
             ("one_times_tone_ignored","extract_features",without(3)),
             ("two_times_tone_ignored","extract_features",without(4)),
             ("other_tone_ignored","extract_features",without(5)))
    baseline=errors(cases); failures=int(baseline>0)
    print(f"BASELINE errors={baseline}/{len(cases)} {'FAIL' if baseline else 'PASS'}")
    for name,attribute,value in mutants:
        with patch.object(engine,attribute,value):
            count=errors(cases)
        print(f"MUTANT {name} errors={count}/{len(cases)} {'CAUGHT' if count else 'SURVIVED'}")
        failures+=not count
    print("PASS" if not failures else "FAIL")
    return int(bool(failures))


if __name__=="__main__": raise SystemExit(main())
