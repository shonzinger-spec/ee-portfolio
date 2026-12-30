# Signal model and processing boundaries

## Generated data

The example synthesizes 500 Hz samples over 20 seconds using ECG-like sums of Gaussian P/QRS/T components. Maternal and fetal beat rates, amplitudes, jitter, baseline wander, mixture noise, and chest-reference noise are configurable. Four abdominal channels are linear mixtures of two generated sources plus noise. The fetal source is deliberately lower amplitude. All values and waveforms are synthetic; morphology and rates are not fitted to a patient population.

## Processing chain

1. Filter all channels and the maternal reference from 8 to 30 Hz with a zero-phase filter. This keeps most QRS energy and removes baseline wander, slow waves and much of the noise.
2. Center the channels, retain two principal directions, and whiten them.
3. Run symmetric FastICA with a tanh nonlinearity and symmetric decorrelation.
4. Label the maternal component as the one most correlated with the chest reference, which must correlate at least 0.5. Treat the other as the fetal candidate.
5. Run normalized LMS on the candidate only if it still correlates with the reference by more than 0.05. In the examples it does not, and running the filter anyway only adds noise.
6. Orient the sign by skewness, without consulting truth labels.
7. Measure beat regularity: the strongest repetition of the energy envelope between 100 and 250 bpm, taking the shortest period when several are strong. Below 0.25 no rate is reported.
8. Run an offline absolute-amplitude peak detector with a 0.24 s dead time and compare detections to generated event timestamps. This scoring step uses simulated truth and is not part of the signal processing path.

The filter band and thresholds were chosen on random seeds 0 to 9; the tests use seeds 100 to 119. Without a fetal signal the regularity score was at most 0.13 in 40 test records. In the clear scenario it was at least 0.86 in all 20. In the noisier setting 10 of 20 records gave a rate, each within 2 bpm of the truth, and the other 10 gave none.

ICA source scale/order/sign are indeterminate by construction; maternal reference only supplies a component identity cue. NLMS is a finite adaptive filter with a configured step size. Its benefits depend on reference quality and signal independence. The examples do not establish performance outside this synthetic source mixture.

## Excluded risks

Simulated beats are almost perfectly regular. Real fetal rhythms vary, which would lower the regularity score. There is no patient ECG data, electrode contact/impedance model, maternal/fetal movement, fetal rate variability, uterine activity, arrhythmia, nonstationary artifact catalog, real-time scheduling analysis, clinical annotation, diagnostic classifier, or medical-device validation. QRS F1 is against generated ground truth only. No fetal-heart-health or clinical monitoring claim is supported.
