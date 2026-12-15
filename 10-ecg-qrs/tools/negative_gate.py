"""Verify that selected detector safeguards catch deliberately degraded behavior."""
from dataclasses import replace
from pathlib import Path
import sys
import numpy as np
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ecg_qrs import DetectorConfig, detect_qrs, generate_ecg


def evaluate(record, config):
    result = detect_qrs(record.voltage_mv, record.sampling_hz, config)
    hits = set(map(int, result.r_peaks_sample))
    matched = sum(any(abs(hit-int(ref)) <= int(.15*record.sampling_hz) for hit in hits)
                  for ref in record.r_peaks_sample)
    return matched / max(1, len(record.r_peaks_sample)), len(hits)


def main():
    record = generate_ecg(duration_s=24, heart_rate_bpm=150, seed=7123,
                          mains_hz=60, noise_scale=1.5)
    baseline, count = evaluate(record, DetectorConfig())
    mutants = {
        "threshold_too_high": replace(DetectorConfig(), threshold_fraction=1.8),
        "refractory_too_long": replace(DetectorConfig(), refractory_ms=700),
    }
    failures = 0
    print("ECG negative gate — one safeguard mutation per scenario")
    print(f"baseline_sensitivity={baseline:.3f} detections={count}")
    for name, mutant in mutants.items():
        sensitivity, mutant_count = evaluate(record, mutant)
        caught = sensitivity < .90 or mutant_count > count * 1.5
        print(f"MUTANT {name} sensitivity={sensitivity:.3f} detections={mutant_count} "
              f"{'CAUGHT' if caught else 'SURVIVED'}")
        failures += not caught
    print("PASS" if failures == 0 else "FAIL")
    return int(failures != 0)


if __name__ == "__main__":
    raise SystemExit(main())
