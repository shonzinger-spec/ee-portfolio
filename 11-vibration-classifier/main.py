"""Smoke validation on generated synthetic accelerometer signals."""
from vibration import make_dataset, classify_window


def main():
    correct=0
    records=make_dataset(seed=9901)
    for expected,signal,fs in records:
        predicted,features,logits=classify_window(signal,fs)
        correct += predicted==expected
        print(f"{expected}: predicted={predicted}, features={features.round(3)}, logits={logits}")
    print(f"synthetic_accuracy={correct/len(records):.3f}")
    return 0 if correct==len(records) else 1


if __name__ == "__main__":
    raise SystemExit(main())
