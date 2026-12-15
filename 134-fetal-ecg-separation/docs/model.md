# Signal model and processing boundaries

## Generated data

The example synthesizes 500 Hz samples over 20 seconds using ECG-like sums of Gaussian P/QRS/T components. Maternal and fetal beat rates, amplitudes, jitter, baseline wander, mixture noise, and chest-reference noise are configurable. Four abdominal channels are linear mixtures of two generated sources plus noise. The fetal source is deliberately lower amplitude. All values and waveforms are synthetic; morphology and rates are not fitted to a patient population.

## Processing chain

1. Center the abdominal channel matrix, retain two principal directions, and whiten them.
2. Run symmetric FastICA with a tanh nonlinearity and symmetric decorrelation.
3. Label the maternal component as the component most correlated with the synthetic chest reference. Treat the other component as the fetal candidate; orient its sign by skewness, without consulting truth labels.
4. Run normalized LMS on the fetal candidate using the maternal chest reference as an adaptive nuisance input; retain the residual.
5. Run an offline absolute-amplitude peak detector and compare detections to generated event timestamps. This scoring step uses simulated truth and is not part of the real-time signal processing path.

ICA source scale/order/sign are indeterminate by construction; maternal reference only supplies a component identity cue. NLMS is a finite adaptive filter with a configured step size. Its benefits depend on reference quality and signal independence. The examples do not establish performance outside this synthetic source mixture.

## Excluded risks

There is no patient ECG data, electrode contact/impedance model, maternal/fetal movement, fetal rate variability, uterine activity, arrhythmia, nonstationary artifact catalog, real-time scheduling analysis, clinical annotation, diagnostic classifier, or medical-device validation. QRS F1 is against generated ground truth only. No fetal-heart-health or clinical monitoring claim is supported.
