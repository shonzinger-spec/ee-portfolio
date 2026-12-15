"""Check that two deliberately broken decision rules are detected."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from vibration import make_dataset, classify_window


def main():
    records=make_dataset(seed=4103)
    failures=0
    for name,mutate in (("force_normal",lambda pred:"normal"),
                        ("reverse_class",lambda pred:"imbalance" if pred!="imbalance" else "normal")):
        errors=0
        for expected,signal,fs in records:
            predicted,_,_=classify_window(signal,fs)
            errors += mutate(predicted) != expected
        caught=errors>0
        print(f"MUTANT {name} errors={errors}/4 {'CAUGHT' if caught else 'SURVIVED'}")
        failures += not caught
    print("PASS" if not failures else "FAIL")
    return int(bool(failures))


if __name__=="__main__": raise SystemExit(main())
