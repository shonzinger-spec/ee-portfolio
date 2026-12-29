"""Verify that each detector safeguard matters: disabling it must break its scenario."""
from dataclasses import replace
from pathlib import Path
import sys
import numpy as np
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tests"))
from ecg_qrs import DetectorConfig, detect_qrs, generate_ecg
from test_ecg_qrs import ecg_with_weak_beats
from validate import score


def scenarios():
    fast = generate_ecg(duration_s=24, heart_rate_bpm=150, seed=7123, mains_hz=60, noise_scale=1.5)
    weak, beats = ecg_with_weak_beats(.35)
    noise = np.random.default_rng(7124).normal(0, .025, 5000)
    return {"fast": (fast.voltage_mv, fast.r_peaks_sample), "weak": (weak, beats),
            "noise": (noise, np.array([], dtype=int))}


def evaluate(scenario, config):
    signal, reference = scenario
    sensitivity, ppv, _, false_positives, _ = score(reference, detect_qrs(signal, 250., config).r_peaks_sample, 38)
    return sensitivity, ppv, false_positives, sensitivity >= .98 and false_positives == 0


def main():
    cases = scenarios()
    base = DetectorConfig()
    mutants = {
        "threshold_too_high": ("fast", replace(base, threshold_fraction=1.8, searchback_rr=np.inf)),
        "refractory_too_long": ("fast", replace(base, refractory_ms=700)),
        "refractory_removed": ("fast", replace(base, refractory_ms=4)),
        "search_back_removed": ("weak", replace(base, searchback_rr=np.inf)),
        "minimum_energy_removed": ("noise", replace(base, min_feature=0.0)),
    }
    print("ECG negative gate - one safeguard mutation per scenario")
    failures = 0
    for name, scenario in cases.items():
        sensitivity, ppv, extra, ok = evaluate(scenario, base)
        print(f"BASELINE {name} sensitivity={sensitivity:.3f} ppv={ppv:.3f} extra={extra} {'PASS' if ok else 'FAIL'}")
        failures += not ok
    for name, (scenario, config) in mutants.items():
        sensitivity, ppv, extra, ok = evaluate(cases[scenario], config)
        print(f"MUTANT {name} on {scenario}: sensitivity={sensitivity:.3f} ppv={ppv:.3f} extra={extra} "
              f"{'SURVIVED' if ok else 'CAUGHT'}")
        failures += ok
    print("PASS" if failures == 0 else "FAIL")
    return int(failures != 0)


if __name__ == "__main__":
    raise SystemExit(main())
