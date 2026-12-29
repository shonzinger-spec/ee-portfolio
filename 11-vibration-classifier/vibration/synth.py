"""Deterministic three-axis synthetic bearing vibration signals."""
import numpy as np

LABELS = ("normal", "imbalance", "outer_race_fault", "misalignment")


def make_dataset(sample_rate_hz=2048.0, duration_s=2.0, seed=1, noise_std=0.12):
    # The impact carrier is at 380 Hz, so a lower rate would alias it.
    if sample_rate_hz < 1024 or duration_s <= 0 or noise_std < 0:
        raise ValueError("sample rate must be >=1024 Hz; duration and noise must be nonnegative")
    rng = np.random.default_rng(seed)
    n = int(round(sample_rate_hz*duration_s))
    t = np.arange(n)/sample_rate_hz
    records=[]
    for label in LABELS:
        phase=rng.uniform(0,2*np.pi)
        x=rng.normal(0,noise_std,(3,n))
        if label == "normal":
            x += .10*np.sin(2*np.pi*30*t+phase)
        elif label == "imbalance":
            x[0] += .85*np.sin(2*np.pi*24*t+phase)
        elif label == "outer_race_fault":
            carrier=np.sin(2*np.pi*380*t+phase)
            impacts=np.maximum(0, np.sin(2*np.pi*72*t+phase))**10
            x[1] += .75*carrier*impacts
        else:
            x[0] += .4*np.sin(2*np.pi*48*t+phase)
            x[1] += .4*np.sin(2*np.pi*48*t+phase+np.pi/2)
            x[2] += .18*np.sin(2*np.pi*96*t+phase)
        records.append((label,x.astype(np.float32),sample_rate_hz))
    return records
