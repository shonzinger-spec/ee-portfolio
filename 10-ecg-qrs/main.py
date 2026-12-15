"""Reproducible synthetic validation for the ECG QRS detector."""
import numpy as np
from ecg_qrs import detect_qrs, generate_ecg


def main() -> int:
    print("ECG QRS detector — synthetic validation only")
    print("Configuration: fs=250 Hz, HR=72 bpm, seed=4101, mains=60 Hz")
    record = generate_ecg(seed=4101)
    result = detect_qrs(record.voltage_mv, record.sampling_hz)
    # Match each reference beat to the nearest unique detection within 150 ms.
    tolerance = int(.150 * record.sampling_hz)
    unmatched = set(result.r_peaks_sample.tolist())
    errors = []
    for ref in record.r_peaks_sample:
        if not unmatched:
            break
        nearest = min(unmatched, key=lambda idx: abs(idx-ref))
        if abs(nearest-ref) <= tolerance:
            errors.append(nearest-ref)
            unmatched.remove(nearest)
    sensitivity = len(errors)/len(record.r_peaks_sample) if len(record.r_peaks_sample) else 0.0
    ppv = len(errors)/(len(errors)+len(unmatched)) if errors or unmatched else 1.0
    passed = sensitivity >= .90 and ppv >= .90
    print(f"reference_beats={len(record.r_peaks_sample)} detected={len(result.r_peaks_sample)} matched={len(errors)}")
    print(f"METRIC sensitivity {sensitivity:.4f}")
    print(f"METRIC positive_predictive_value {ppv:.4f}")
    print(f"METRIC median_timing_error_ms {np.median(np.abs(errors))*1000/record.sampling_hz if errors else float('inf'):.2f}")
    print("PASS" if passed else "FAIL")
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
