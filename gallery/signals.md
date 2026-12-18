[← All projects](../README.md#browse-by-field)

# Biomedical signals and audio

Select a figure to open the project, its method and its results. All examples use simulated or synthetic inputs.

<table>
<tr>
<td width="50%" valign="top"><a href="../06-ppg-spo2/"><strong>06 · Pulse oximetry</strong><br><br><img src="../06-ppg-spo2/docs/img/signal_chain.png" alt="Pulse oximetry" width="440"></a><br><br>How can a pulse oximeter separate a heartbeat from changes in room lighting?</td>
<td width="50%" valign="top"><a href="../07-fault-tree-risk/"><strong>07 · Infusion pump fault tree</strong><br><br><img src="../07-fault-tree-risk/docs/img/fault_tree.png" alt="Infusion pump fault tree" width="440"></a><br><br>Which combinations of faults could interrupt a simulated insulin delivery?</td>
</tr>
<tr>
<td width="50%" valign="top"><a href="../08-nibp-oscillometric/"><strong>08 · Oscillometric cuff pressure</strong><br><br><img src="../08-nibp-oscillometric/docs/img/cuff_trace.png" alt="Oscillometric cuff pressure" width="440"></a><br><br>How can an arm cuff infer blood pressure from tiny pressure pulses?</td>
<td width="50%" valign="top"><a href="../09-emg-fatigue/"><strong>09 · EMG muscle fatigue</strong><br><br><img src="../09-emg-fatigue/docs/img/dose_response.png" alt="EMG muscle fatigue" width="440"></a><br><br>What changes in a muscle signal when someone sustains the same effort?</td>
</tr>
<tr>
<td width="50%" valign="top"><a href="../10-ecg-qrs/"><strong>10 · ECG beat detection</strong><br><br><img src="../10-ecg-qrs/docs/img/ecg_detection.png" alt="ECG beat detection" width="440"></a><br><br>How can software count heartbeats without counting a noisy spike twice?</td>
<td width="50%" valign="top"><a href="../15-eeg-alpha/"><strong>15 · EEG alpha rhythm</strong><br><br><img src="../15-eeg-alpha/docs/img/filter_response.png" alt="EEG alpha rhythm" width="440"></a><br><br>When is an apparent increase in brain-wave activity actually a bad recording?</td>
</tr>
<tr>
<td width="50%" valign="top"><a href="../16-hearingaid/"><strong>16 · Hearing aid compression</strong><br><br><img src="../16-hearingaid/docs/img/crossover_bank.png" alt="Hearing aid compression" width="440"></a><br><br>How can an audio processor lift quiet speech without amplifying a door slam just as much?</td>
<td width="50%" valign="top"><a href="../36-pacemaker-defib-sim/"><strong>36 · Defibrillation transient protection</strong><br><br><img src="../36-pacemaker-defib-sim/docs/img/defib_protection.png" alt="Defibrillation transient protection" width="440"></a><br><br>How much of a simulated electrical surge reaches a sensing input?</td>
</tr>
<tr>
<td width="50%" valign="top"><a href="../38-ultrasonic-bubble-demod/"><strong>38 · Ultrasonic bubble detection</strong><br><br><img src="../38-ultrasonic-bubble-demod/results/detection.png" alt="Ultrasonic bubble detection" width="440"></a><br><br>Can a brief change in an ultrasonic signal reveal a bubble passing through a tube?</td>
<td width="50%" valign="top"><a href="../40-fall-detection-fsm/"><strong>40 · Fall detection</strong><br><br><img src="../40-fall-detection-fsm/results/scenarios.png" alt="Fall detection" width="440"></a><br><br>How can a wearable distinguish a fall from a sudden but harmless movement?</td>
</tr>
<tr>
<td width="50%" valign="top"><a href="../132-anesthesia-controller/"><strong>132 · Anesthesia feedback model</strong><br><br><img src="../132-anesthesia-controller/output/nominal/loop_plot.svg" alt="Anesthesia feedback model" width="440"></a><br><br>What happens to a feedback controller when its monitor falls behind?</td>
<td width="50%" valign="top"><a href="../134-fetal-ecg-separation/"><strong>134 · Fetal ECG separation</strong><br><br><img src="../134-fetal-ecg-separation/output/crosstalk/separation_plot.svg" alt="Fetal ECG separation" width="440"></a><br><br>Can a weak heartbeat be separated from a stronger rhythm recorded by the same sensors?</td>
</tr>
<tr>
<td width="50%" valign="top"><a href="../136-dialysis-pump-controller/"><strong>136 · Dialysis pump state machine</strong><br><br><img src="../136-dialysis-pump-controller/docs/img/pump_state_trace.png" alt="Dialysis pump state machine" width="440"></a><br><br>How should a simulated pump respond when a sensor stops updating?</td>
<td width="50%" valign="top"><a href="../138-pwv-estimator/"><strong>138 · Pulse wave velocity</strong><br><br><img src="../138-pwv-estimator/output/low_noise/wave_plot.svg" alt="Pulse wave velocity" width="440"></a><br><br>How can two pulse recordings reveal how fast a wave traveled?</td>
</tr>
<tr>
<td width="50%" valign="top"><a href="../140-cochlear-implant-dsp/"><strong>140 · Cochlear implant filter bank</strong><br><br><img src="../140-cochlear-implant-dsp/output/two_tone/overview.svg" alt="Cochlear implant filter bank" width="440"></a><br><br>How can a processor represent a changing sound using only a few active channels?</td>
<td width="50%" valign="top"><a href="../141-dicom/"><strong>141 · Synthetic CT image enhancement</strong><br><br><img src="../141-dicom/docs/img/ct_enhancement.png" alt="Synthetic CT image enhancement" width="440"></a><br><br>How do you smooth a synthetic scan without blurring an important boundary?</td>
</tr>
<tr>
<td width="50%" valign="top"><a href="../221-fixed-point-equalizer/"><strong>221 · Fixed-point audio equalizer</strong><br><br><img src="../221-fixed-point-equalizer/docs/response.png" alt="Fixed-point audio equalizer" width="440"></a><br><br>Can a small processor adjust bass, mids and treble using only integer math?</td>
</tr>
<tr>
<td width="50%" valign="top"><a href="../133-biphasic-load/"><strong>133 · Adaptive biphasic discharge into a dummy load</strong><br><br><img src="../docs/previews/133.jpg" alt="Adaptive biphasic discharge into a dummy load" width="440"></a><br><br>Can a pulse stop at the same remaining energy as the load changes?</td>
<td width="50%" valign="top"><a href="../135-rf-phantom/"><strong>135 · RF absorption in a layered phantom</strong><br><br><img src="../docs/previews/135.jpg" alt="RF absorption in a layered phantom" width="440"></a><br><br>How does a lossy inclusion change the path of an RF pulse?</td>
</tr>
<tr>
<td width="50%" valign="top"><a href="../137-fluid-occlusion/"><strong>137 · Delayed fluid-loop recovery</strong><br><br><img src="../docs/previews/137.jpg" alt="Delayed fluid-loop recovery" width="440"></a><br><br>Why does pressure dip when a blocked outlet reopens?</td>
<td width="50%" valign="top"><a href="../139-conductive-sheet/"><strong>139 · Field-dependent conduction in a phantom</strong><br><br><img src="../docs/previews/139.jpg" alt="Field-dependent conduction in a phantom" width="440"></a><br><br>How does electrode spacing redistribute a field across a conductive sheet?</td>
</tr>
</table>

[← All projects](../README.md#browse-by-field)
