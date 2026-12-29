"""Order-based vibration features and a transparent rule classifier."""
import numpy as np
from scipy.signal import hilbert

FEATURE_NAMES=("rms", "kurtosis", "crest_factor", "amplitude_1x", "amplitude_2x",
               "amplitude_other", "envelope_line_hz", "envelope_line_ratio")
CLASSES=("normal", "imbalance", "outer_race_fault", "misalignment", "unknown")

# Decision limits for the synthetic signals. They are not machine severity limits.
MIN_AXIS_RMS_M_S2=1e-4          # an axis below this is treated as disconnected
TONE_LIMIT_M_S2=.25             # smallest tone amplitude that counts as a fault
ENVELOPE_RATIO_LIMIT=5.5        # impact-rate line over the median envelope spectrum
IMPACT_BAND_HZ=200.0            # impacts are sought above this frequency
MIN_REVOLUTIONS=8


def _amplitude_spectrum(x):
    """Single-sided amplitude per axis with a Hann window."""
    window=np.hanning(x.shape[1])
    return np.abs(np.fft.rfft(x*window,axis=1))*2/window.sum()


def extract_features(acceleration_m_s2, sample_rate_hz, shaft_hz=24.0):
    x=np.asarray(acceleration_m_s2,dtype=np.float64)
    if x.ndim != 2 or x.shape[0] != 3 or x.shape[1] < 64 or not np.isfinite(x).all():
        raise ValueError("expected finite 3xN acceleration array, N>=64")
    if sample_rate_hz < 1024 or not 5 <= shaft_hz <= 60:
        raise ValueError("sample rate must be >=1024 Hz and shaft speed 5 to 60 Hz")
    if x.shape[1]*shaft_hz/sample_rate_hz < MIN_REVOLUTIONS:
        raise ValueError("window must cover at least 8 shaft revolutions")
    centered=x-x.mean(axis=1,keepdims=True)
    rms=np.sqrt(np.mean(centered**2))
    kurt=np.mean(centered**4)/(np.mean(centered**2)**2+1e-12)
    crest=np.max(np.abs(centered))/(rms+1e-12)
    frequencies=np.fft.rfftfreq(x.shape[1],1/sample_rate_hz)
    bin_hz=frequencies[1]

    # Combine the axes, then read the tones at one and two times shaft speed. The
    # tolerance covers the Hann main lobe and 3 % speed error.
    combined=np.sqrt(np.sum(_amplitude_spectrum(centered)**2,axis=0))
    order=[np.abs(frequencies-k*shaft_hz)<=max(2*bin_hz,.03*k*shaft_hz) for k in (1,2)]
    near=[np.abs(frequencies-k*shaft_hz)<=max(2*bin_hz,.03*k*shaft_hz)+2*bin_hz for k in (1,2,4)]
    other=(frequencies>=max(5,2*bin_hz))&(frequencies<IMPACT_BAND_HZ)&~near[0]&~near[1]&~near[2]
    one,two=(combined[mask].max() for mask in order)
    rest=combined[other].max()

    # Impacts ring a resonance. Remove the low band, take the envelope, and look for a
    # line at the repetition rate, whatever the resonance frequency is.
    spectrum=np.fft.rfft(centered,axis=1)
    spectrum[:,frequencies<IMPACT_BAND_HZ]=0
    envelope=np.abs(hilbert(np.fft.irfft(spectrum,x.shape[1],axis=1),axis=1))
    lines=_amplitude_spectrum(envelope-envelope.mean(axis=1,keepdims=True))
    band=(frequencies>=2.5*shaft_hz)&(frequencies<=10*shaft_hz)
    ratios=lines[:,band]/(np.median(lines[:,band],axis=1,keepdims=True)+1e-12)
    _,column=np.unravel_index(np.argmax(ratios),ratios.shape)
    return np.array([rms,kurt,crest,one,two,rest,frequencies[band][column],ratios.max()],dtype=np.float64)


def classify_window(acceleration_m_s2, sample_rate_hz, shaft_hz=24.0):
    """Return (class, features, one-hot scores). Shaft speed must be known.

    One label is returned per window. A bearing fault is reported first, then the larger
    of the two shaft-order tones. A strong tone at another frequency or a silent axis is
    "unknown" rather than "normal".
    """
    features=extract_features(acceleration_m_s2,sample_rate_hz,shaft_hz)
    axis_rms=np.asarray(acceleration_m_s2,dtype=np.float64).std(axis=1)
    one,two,rest,_,ratio=features[3:]
    if axis_rms.min() < MIN_AXIS_RMS_M_S2:
        predicted="unknown"
    elif ratio >= ENVELOPE_RATIO_LIMIT:
        predicted="outer_race_fault"
    elif max(one,two) >= TONE_LIMIT_M_S2:
        predicted="imbalance" if one >= two else "misalignment"
    elif rest >= TONE_LIMIT_M_S2:
        predicted="unknown"
    else:
        predicted="normal"
    scores=np.zeros(len(CLASSES),dtype=np.int32)
    scores[CLASSES.index(predicted)]=1
    return predicted,features,scores
