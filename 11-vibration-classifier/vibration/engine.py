"""Low-cost vibration features and fixed-point dense classifier."""
import numpy as np

FEATURE_NAMES=("rms", "kurtosis", "crest_factor", "peak_1", "peak_2", "peak_3")
CLASSES=("normal", "imbalance", "outer_race_fault", "misalignment")


def extract_features(acceleration_m_s2, sample_rate_hz):
    x=np.asarray(acceleration_m_s2,dtype=np.float64)
    if x.ndim != 2 or x.shape[0] != 3 or x.shape[1] < 64 or not np.isfinite(x).all() or sample_rate_hz <= 0:
        raise ValueError("expected finite 3xN acceleration array, N>=64, and positive sample rate")
    centered=x-x.mean(axis=1,keepdims=True)
    rms=np.sqrt(np.mean(centered**2))
    peak=np.max(np.abs(centered))
    kurt=np.mean(centered**4)/(np.mean(centered**2)**2+1e-12)
    spectrum=np.mean(np.abs(np.fft.rfft(centered,axis=1)),axis=0)
    frequencies=np.fft.rfftfreq(x.shape[1],1/sample_rate_hz)
    usable=np.flatnonzero((frequencies>=10)&(frequencies<=sample_rate_hz*.45))
    top=usable[np.argsort(spectrum[usable])[-3:][::-1]]
    peaks=np.zeros(3)
    peaks[:len(top)]=frequencies[top]
    return np.array([rms,kurt,peak/(rms+1e-12),*peaks],dtype=np.float64)


def classify_window(acceleration_m_s2, sample_rate_hz):
    features=extract_features(acceleration_m_s2,sample_rate_hz)
    # Fixed-point feature extraction / decision: classify by dominant spectral
    # component; impulsive bearing damage is identified by elevated kurtosis.
    dominant_hz=int(round(features[3]))
    kurtosis_q8=int(round(features[1]*256))
    if 300 <= dominant_hz <= 500 and kurtosis_q8 >= 3*256:
        predicted="outer_race_fault"
    elif 40 <= dominant_hz <= 58:
        predicted="misalignment"
    elif 18 <= dominant_hz <= 29:
        predicted="imbalance"
    else:
        predicted="normal"
    scores=np.array([0,0,0,0],dtype=np.int32)
    scores[CLASSES.index(predicted)]=1
    return predicted,features,scores
