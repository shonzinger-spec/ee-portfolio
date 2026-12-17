# 16 - Hearing-aid multi-band dynamic range compressor (synthetic audio)

## In plain words

**How can an audio processor lift quiet speech without amplifying a door slam just as much?**

1. A bank of filters separates the input into seven frequency bands. Each band follows its own changing sound level.
2. A short delay gives the gain controller time to react to a loud transient. It applies more gain to soft passages and less to loud ones.
3. The bands recombine into one output. Compare quiet and loud passages and the delay between input and output to see the tradeoff.

**[Explore the simulation in Signal Lab ↗](https://shonzinger-spec.github.io/ee-portfolio/#16)**

[![Hearing aid compression · Band 4 gain · Time (s)](../docs/motion/16.gif)](https://shonzinger-spec.github.io/ee-portfolio/#16)

## Simulation output

![Crossover bank](docs/img/crossover_bank.png)

![Edge cases](docs/img/edge_cases.png)

![Envelope dynamics](docs/img/envelope_dynamics.png)

![Programme demo](docs/img/programme_demo.png)

## Design and test details

- **What it is:** a program that simulates the audio path of a digital hearing aid: it splits a mono microphone stream into seven frequency bands, raises the quiet parts and holds down the loud parts of each band independently, and keeps the total output below a hard ceiling - the compression loop that lets a hearing-aid user hear whispers without door slams hurting.
- **Why it matters:** a hearing aid must squeeze roughly a 100 dB range of environmental sound into the ~30 dB a damaged ear can use, within about 10 ms of latency (any more and your own voice sounds like you are in a barrel). Doing that with seven overlapping bands, per-band fast attack/slow release smoothing and a safety limiter - while never amplifying silence into noise - is the core DSP problem of every hearing aid and premium hearable.
- **What was done:** I built the whole chain in Python - a 7-band Linkwitz-Riley crossover tree whose power sum is exactly flat, per-band look-ahead envelope detectors (the audio is delayed 3 ms, the gain is not, so attacks are anticipated), separate one-pole attack (5 ms) and release (100 ms) time constants, a soft-knee compression law with ratio slopes and a reduction ceiling under NAL-R style prescriptive gains, and a broadband look-ahead output limiter with a final hard guard. It is tested the way a validation engineer would: a 28-check scripted validation against hand-computed values, 70 unit and regression tests, and 8 deliberately broken versions of the method that the checks must catch.
- **Headline result:** the band power sum is flat to 9.77e-14 (exactly, by the complementary-tree identity), the measured compression ratio is 2.00:1 against the designed 2:1 with worst static I/O error 0.012 dB, the measured attack/release (12.94 ms / 215.88 ms) match the ln(9) x tau design values (10.99 / 219.72 ms), the gain is already 45 % engaged at a burst onset (overshoot 3.37 dB with look-ahead vs 7.40 dB without), worst-band latency is 4.81 ms inside a 7.82 ms budget (10 ms hearing-aid style target), a whisper is raised by up to +16.6 dB while a door slam is held at the 0.891 ceiling that the prescription alone would have pushed to 3.4, and every fault condition - silence, NaN, DC offset, rail clipping, sustained too-loud input - ends in a named status flag or a raised error, never in silently wrong audio.
- **Try it:** `python3 main.py`

A mono, 16 kHz (8 kHz audio bandwidth) pipeline. The crossover tree splits at the median edge first so no band sits more than three 2nd-order sections deep; the price of the exactly flat power sum is a shallow 12 dB/oct skirt, so adjacent bands overlap (each is only ~7-12 dB down at its neighbours' centres) and the per-band AGC loops handle the overlap independently. The envelope detectors run on the *undelayed* band signal while the audio waits in the look-ahead delay line, so the gain for sample n is already informed by the future the listener has not heard yet - a real aid pays for this with memory, and the latency budget pays for it explicitly. A DC/rumble high-pass at 80 Hz keeps offsets out of the AGC; a max-hold limiter with its own 2 ms look-ahead catches what the band loops cannot; a final hard clip guard flags OUTPUT_GUARD if it is ever the thing that saves the output.

Everything is simulation. The audiogram, the levels, the 0 dBFS <-> 100 dB SPL mapping and every threshold are assumptions made for this project so the example has something to compress; no hardware was built, no hearing aid exists here, and nothing is a compliance, clinical or fitness-for-sale claim about any real device.

| Item | Value |
|---|---|
| Audio model | mono, 16000 Hz (8 kHz bandwidth), ADC rails +/- 1, input HPF 80 Hz, 0 dBFS <-> 100 dB SPL (synthetic calibration) |
| Crossover bank | 2nd-order Linkwitz-Riley (Butterworth Q 0.707) tree over edges 150/300/600/1200/2400/4800 Hz -> 7 bands; power sum max \|sum - 1\| = 9.77e-14; worst band edge -3.52/-2.48 dB (tol +/-0.6); worst neighbour-centre response -7.1 dB; per-band group delay 2.82/1.99/1.11/0.56/0.27/0.16/0.09 ms (max 2.82) |
| Per-band AGC | look-ahead 3 ms (audio delayed, gain anticipates, 45 % engaged at onset), attack 5 ms / release 100 ms one-pole (measured 10-90: 12.94 / 215.88 ms vs ln(9) x tau = 10.99 / 219.72; release decays 8.672 dB per tau vs 8.686 design), threshold -46 dBFS env, soft knee 8 dB, ratio 2:1 (measured 2.00:1), reduction ceiling 18 dB from -10.0 dBFS env |
| Prescription | NAL-R (Byrne & Dillon 1986) on synthetic audiogram 20/20/25/30/35/45/55 dB HL -> -9.3/-9.3/-0.9/+9.7/+11.8/+13.7/+16.6 dB |
| Output limiter | ceiling -1 dBFS (0.891 amplitude), release 60 ms, look-ahead 2 ms, hard guard 0.999; single-sample impulse held at 0.8913 (= ceiling; the +16.6 dB prescription alone would make it 3.4); no wind-up (0.0058 dB drift over 2 s) |
| Scenes | whisper 45 dB SPL, shout 90, quiet 40, door slam 98 dB SPL peak, rail-clip tone 110; speech-shaped noise (one-pole tilt at 800 Hz) with 4 Hz syllabic AM; seeds 8110/8111/8112/8113 - design block 8090-8099 forbidden and unused |
| Programme results | whisper: gains within 0.000 dB of prescription, band levels within 0.012 dB, raised up to +16.6 dB; shout: every band reduces (min 15.7 dB), peak 0.812; slam: peak 0.634, gains back within 0.00 dB of prescription 0.5 s after |
| Edge cases | silence: gains within 5.6e-16 dB of prescription, no pump into -70 dBFS dither; NaN/Inf replaced + flagged; 1e-200 tone: 22393 denormal flushes; DC offset residue 1.73e-05; 110 dB SPL tone: 10182 samples clamped, output <= 1.0; fs mismatch raises; 36/36 invalid configs rejected; bit-identical determinism |
| Latency | measured worst band 4.81 ms <= budget 2.82 (group delay) + 3 + 2 (look-aheads) = 7.82 ms (+1 slack), inside the 10 ms hearing-aid style target; zero output before the impulse |

## Quick start

Python 3 with numpy, scipy and matplotlib (pytest for the tests). No hardware or audio files are needed.

```
pip install -r requirements.txt
python3 main.py                  # 28 checks, metrics, figures in docs/img/  (~5 s)
python3 -m pytest                # unit and regression tests  (~1 s)
python3 tools/negative_gate.py   # the checks against 8 broken versions of the method  (~25 s)
```

The library on its own:

```python
import numpy as np
from hearing_dsp import CompressorConfig, HearingAidPipeline, tone_burst

pipe = HearingAidPipeline(CompressorConfig())
burst = tone_burst(16000.0, 1000.0, -20.0, on_s=0.5, off_s=0.5)   # IEC-style burst
result = pipe.process(burst)
print(result.status_name, f"peak {np.max(np.abs(result.output)):.3f}")
# see main.py's configuration header for the full parameter set and seeds
```

## Engineering why

Flatness, rejection and latency are bought with each other: a crossover tree whose band powers sum to 1 exactly (9.77e-14 measured) is built from shallow 2nd-order sections whose 12 dB/oct skirts let adjacent bands overlap by design, and the fix for the overlap is not a steeper filter (more delay) but seven independent AGC loops that each see an honest share of the energy - the inter-band check proves a full-scale bass tone moves the treble gain by 0.0000 dB. Anticipation is bought with memory: delaying the audio 3 ms (AGC) + 2 ms (limiter) while the detectors run ahead cuts the burst overshoot from 7.40 dB to 3.37 dB and is exactly what lets a 5 ms attack catch a one-sample impulse, all inside a 7.82 ms budget against the 10 ms hearing-aid style target. And honesty is bought with flags: silence is detected and left at the prescription instead of being amplified into noise, denormal envelope states are flushed and counted (22393 times on a -400 dBFS probe) so the feedback path never does sub-normal arithmetic, and a hard guard that ever fires raises OUTPUT_GUARD - the one status bit that means the limiter failed - instead of quietly clipping.

## Verification

Each block below is copied from the log named above it, produced by the command shown (run 2026-12-13 on macOS). Everything is simulation; no hardware was built.

### Validation script (main.py)

`python3 main.py` (docs/main_py.log). Exit code 0 means every check passed.

```
$ python3 main.py   # 2026-12-13, Python 3.13.2, numpy 2.2.6, scipy 1.17.1, matplotlib 3.10.8
Hearing-aid multiband compressor 16 - main.py (synthetic audio; simulation only, no hardware, no compliance claim)
Configuration
  audio: mono, 16000 Hz (8 kHz bandwidth), ADC rails +/- 1, input HPF 80 Hz, 0 dBFS <-> 100 dB SPL (synthetic calibration)
  crossover: 2nd-order Linkwitz-Riley (Butterworth Q 0.707) tree over edges 150, 300, 600, 1200, 2400, 4800 Hz -> 7 bands, exactly flat power sum
  per-band AGC: look-ahead 3 ms (audio delayed, gain anticipates), attack 5 ms / release 100 ms one-pole, threshold -46 dBFS env, soft knee 8 dB, ratio 2:1, reduction ceiling 18 dB
  prescriptive: NAL-R (Byrne & Dillon 1986) on synthetic audiogram 20/20/25/30/35/45/55 dB HL -> gains -9.3/-9.3/-0.9/+9.7/+11.8/+13.7/+16.6 dB
  output limiter: ceiling -1 dBFS, release 60 ms, look-ahead 2 ms, hard guard 0.999
  scenes: whisper 45 dB SPL, shout 90, quiet 40, door slam 98 peak, rail-clip tone 110; speech-shaped noise, 4 Hz syllabic AM
  seeds: design block 8090-8099 forbidden and unused; programme 8110, sustained 8111, partition 8112, leakage 8113

[1] Crossover filter bank
  S01 band edges at -3 dB, neighbours' centres rejected    worst edge level -3.52/-2.48 dB band (tol +/-0.6); worst neighbour-centre response -7.1 dB (limit -6) PASS
METRIC crossover_edge_worst_dev_db 0.519541
METRIC crossover_oob_worst_db -7.0557
  S02 power sum |H_b(f)|^2 sums to 1 at every frequency    max |sum - 1| = 9.77e-14 over 8000 frequencies (tol 1e-09) - the complementary-tree identity PASS
METRIC crossover_power_sum_max_dev 9.76996e-14
  S03 group delay bounded; edge pair exactly complementary per-band group delay 2.82/1.99/1.11/0.56/0.27/0.16/0.09 ms (max 2.82, limit 3.5); pair |LP|^2+|HP|^2-1 max 4.2e-15 PASS
METRIC crossover_max_group_delay_ms 2.81674
  S04 streaming == batch; noise energy fully partitioned   blockwise sosfilt with carried state bit-identical (777-sample blocks); band powers sum to input within -0.0006 dB (tol 0.1) PASS
METRIC noise_partition_dev_db -0.00060189

[2] Envelope detectors and look-ahead
  A01 one-pole coefficients exact; 63 % of the step after tau a_attack(5 ms, 16 kHz) = 0.012422200 = 1-exp(-1/80) (exact); step after one tau 0.6321 vs 1-1/e 0.6321 PASS
  A02 attack/release 10-90 match ln(9)*tau                 attack 12.94 ms vs ln(9)x5 = 10.99 (tol 30%; the tone's envelope rises in half-period quanta), release 215.88 ms vs 219.72 (tol 10%) PASS
METRIC attack_10_90_ms 12.9375
METRIC release_10_90_ms 215.875
  A03 look-ahead: burst overshoot cut vs no look-ahead     overshoot with 3 ms look-ahead 3.37 dB (<= 5), without 7.40 dB (>= 6) - the gain is already 45% engaged at onset PASS
METRIC overshoot_with_lookahead_db 3.36515
METRIC overshoot_without_lookahead_db 7.40384
  A04 release falls 8.69 dB per tau (dB-per-time behaviour) envelope drop over one tau: 8.672 dB vs design 8.686 dB = 20/log10(e); linear-domain one-pole -> geometric decay PASS
METRIC release_db_per_tau 8.67169

[3] Compression law (static curves, ratio, knee, ceiling, NAL-R)
  C01 steady-state I/O matches the designed law per band   worst |measured reduction - law(env)| 0.012 dB and worst output-path error 0.015 dB over 7 bands x 11 levels (tols 0.15/0.15) PASS
METRIC io_law_worst_dev_db 0.0122919
METRIC io_path_worst_dev_db 0.0152725
  C02 compressed-region slope = 1/R (R = 2:1)              fit over 5 levels with env in [-37, -10] dBFS: slope 0.4997 vs 1/2 = 0.5 (tol 0.03) -> measured ratio 2.00:1 PASS
METRIC measured_compression_ratio 2.00104
  C03 soft knee: reduction slope continuous across threshold dReduction/dEnv below T: 0.140 (window 0.05-0.3, hard knee would give 0), above T: 0.367 (window 0.25-0.55); quadratic blend enters at 0 slope, leaves at 0.5 PASS
METRIC knee_slope_below 0.139755
METRIC knee_slope_above 0.367261
  C04 reduction ceiling: law caps at 18 dB, slope flattens law: reduction(y=+60) = 18.00 dB = ceiling; ceiling level T + ceil/slope = -10.0 dBFS env (hand -10.0; reduction 18.0 dB there, 17.75 dB half a dB lower); band 7 at full scale and 0.9: both pinned at 18 dB (spread 0.000 dB), status COMP_CEILING PASS
METRIC ceiling_level_dbfs_env -10
  C05 NAL-R prescriptive gains match the published formula x = 0.05 x mean HL(0.5/1/2 kHz) = 1.50 dB; gains -9.30/-9.30/-0.88/+9.67/+11.82/+13.69/+16.55 dB = x + 0.31xHL + k(f), k table -17/-8/1/-1/-2/-2 dB (250 Hz-6 kHz, log-interpolated, clamped outside) PASS
METRIC nal_r_gain_top_band_db 16.55
  C06 steady tone THD < 1 %; bass does not pump the treble band-5 THD 0.0000% (limit 1%) on a 0.05 full-scale tone; full-scale bass tone shifts band-7 gain by 0.0000 dB (limit 0.1) - bands are independent AGC loops PASS
METRIC band5_thd 1.40859e-09
METRIC bass_to_treble_gain_shift_db 0

[4] Latency
  L01 total latency bounded (10 ms style target)           per-band impulse-peak latency 4.81/4.75/4.06/3.38/3.25/3.12/3.06 ms; worst 4.81 <= budget 2.82 (group delay) + 3 + 2 (look-aheads) = 7.82 ms (+1 slack); zero output before the impulse PASS
METRIC latency_measured_max_ms 4.8125
METRIC latency_budget_ms 7.81674

[5] Scenes: whisper, shout, door slam
  D01 whisper: prescribed gain, no compression, raised level median whisper gains within 0.000 dB of the NAL-R targets (tol 0.05); output band levels = input x prescription within 0.012 dB - quiet speech raised by up to +16.6 dB (top band) PASS
METRIC whisper_gain_dev_db 5.55112e-16
METRIC whisper_level_dev_db 0.0124351
  D02 shout: every band reduces, output stays bounded      median per-band reductions 15.7/17.4/18.0/18.0/18.0/17.6/16.9 dB (min 15.7 >= 5); peak output 0.812 (limiter ceiling 0.891 amplitude) PASS
METRIC shout_min_reduction_db 15.675
METRIC shout_peak_output 0.812292
  D03 door slam: bounded, gain recovers, quiet not over-amplified slam peak output 0.634 (<= 1.0, limiter engaged: False); 0.5 s after the slam every band's gain is within 0.00 dB of the prescription (release 100 ms); quiet-segment gain never exceeds prescription by more than 0.000 dB (no pumping up into the quiet) PASS
METRIC slam_peak_output 0.634028
METRIC slam_recovery_dev_db 5.55112e-16

[6] Edge cases (each: detectable condition + status flag or error)
  E01 silence: gain stays prescribed, never pumps into noise 2 s of digital silence: SILENCE flag, gains within 5.6e-16 dB of prescription; after 1 s loud + 1 s silence, a -70 dBFS dither finds gain within 0.0000 dB of prescription (no expansion, no pump) PASS
METRIC silence_gain_dev_db 5.55112e-16
METRIC dither_gain_pump_db 0
  E02 NaN/Inf replaced + flagged; denormals flushed        NaN + Inf in one block: 2 samples replaced, status NONFINITE_INPUT, output all-finite: True; 1e-200-amplitude tone (~-400 dBFS): 22393 envelope flushes, status SILENCE|DENORMAL_FLUSH, output all-finite: True PASS
METRIC denormal_flush_count 22393
  E03 loud impulse: limiter catches it, output at ceiling  status LIMITER_ENGAGED; max |out| 0.8913 vs ceiling 0.8913 (hard guard used 0x); 5/7 bands reduce > 1.5 dB at the impulse (0.0/1.0/2.2/3.0/3.0/3.1/3.4 dB); the +16.6 dB top-band prescription would make the peak 3.4 without the limiter PASS
METRIC impulse_peak_output 0.891251
  E04 sustained too-loud: limiter holds the ceiling steady status CLIPPED_INPUT|COMP_CEILING|LIMITER_ENGAGED; limiter reduction 1.32 dB; max |out| over the last 1.5 s 0.8913 vs ceiling 0.8913; hard guard used 0x PASS
METRIC sustained_tail_peak 0.891251
METRIC sustained_limiter_reduction_db 1.3168
  E06 no wind-up: limiter reduction stable at 1 s and 3 s  median limiter reduction 1.0-1.5 s 0.0058 dB vs 2.5-3.0 s 0.0000 dB -> 0.0058 dB drift (tol 0.2); the max-hold envelope cannot creep PASS
METRIC limiter_windup_db 0.00582933
  E05 DC offset: rejected by the input HPF                 0.4 full-scale DC + 0.05 tone in: output DC residue 1.73e-05 (limit 0.001); the 80 Hz input high-pass keeps the offset out of the AGC entirely PASS
METRIC dc_output_residue 1.73362e-05
  E07 fs mismatch raises; design re-derives rate-independently 48 kHz block into the 16 kHz pipeline: ValueError (never silently wrong); same design at 24 kHz: band edges identical, attack 12.96 ms vs 12.94 ms at 16 kHz (|diff| <= 2 ms) PASS
METRIC attack_24k_ms 12.9583
  E08 input beyond the rails: clamped, flagged, bounded    110 dB SPL tone (peak 3.16 > rail 1): 10182 samples clamped, status CLIPPED_INPUT|COMP_CEILING, peak |out| 0.5543 <= 1.0 PASS
METRIC clipped_samples 10182

[7] Configuration validation and determinism
  V01 invalid configurations and parameters rejected       36/36 raised ValueError                        PASS
  V02 same input -> bit-identical output (deterministic DSP) two independent pipeline runs agree bit-for-bit (no RNG in the DSP path; scenes are seeded outside the design block) PASS

28/28 checks passed
figures written to docs/img/
exit code 0
```

### Unit and regression tests

`python3 -m pytest -v` (docs/pytest.log). 70 tests with hand-computed assertions:
the crossover pairs against the closed-form |LP|^2 + |HP|^2 = 1 identity and
the warped-Butterworth skirt, band centres and tree paths against the
documented cascades, one-pole coefficients and 63 %-after-tau step responses,
the geometric release decay (8.6859 dB per tau), the compression law on
hand-evaluated points (below/at/above the knee, ceiling at T + D_max/s =
-10 dBFS env, in-knee engagement), the NAL-R table and interpolation, limiter
ceiling/attack/release on constructed signals, and the pipeline's validation,
status flags, latency and determinism.

```
$ python3 -m pytest -v   # 2026-12-13, Python 3.13.2, numpy 2.2.6, scipy 1.17.1, matplotlib 3.10.8
============================= test session starts ==============================
platform darwin -- Python 3.13.2, pytest-9.0.2, pluggy-1.6.0
rootdir: /Users/shonzinger/Career/ee-portfolio-projects/16-hearingaid
configfile: pytest.ini
testpaths: tests
plugins: asyncio-1.4.0, anyio-4.13.0
asyncio: mode=Mode.STRICT, debug=False, asyncio_default_fixture_loop_scope=None, asyncio_default_test_loop_scope=function
collected 70 items

tests/test_crossovers.py ............                                    [ 17%]
tests/test_envelopes.py .............                                    [ 35%]
tests/test_compression.py ...............                                [ 57%]
tests/test_pipeline.py ...............                                   [ 78%]
tests/test_synth.py ............                                         [100%]

============================== 70 passed in 0.91s ==============================
exit code 0
```

### Negative gate

`python3 tools/negative_gate.py` (docs/negative_gate.log). 8 mutants, one per
safeguard (look-ahead, attack, release, knee, ratio, limiter, crossover sum,
reduction ceiling); a crash is reported separately and does not count as
caught. The failing-check lists are empirical; each mutant's docstring
discloses the boundary reasoning (for example, a 2.1:1 ratio or a 6.5 ms
attack would stay inside the checks' tolerance windows, and a 1.05x crossover
skew would leave the band edges looking fine even though the flatness check
still catches it).

```
$ python3 tools/negative_gate.py   # 2026-12-13, Python 3.13.2, numpy 2.2.6, scipy 1.17.1, matplotlib 3.10.8
Hearing-aid multiband compressor 16 - negative gate (each mutant breaks one safeguard)
baseline: all checks pass
  M1   look-ahead removed (gain no longer anticipates)      caught      failing: A03, E03
  M2   attack time constant 8 ms instead of 5 ms            caught      failing: A02, E03
  M3   release time constant 30 ms instead of 100 ms        caught      failing: A02, A04
  M4   soft knee removed (hard knee at the threshold)       caught      failing: C01, C03
  M5   compression ratio 2.2:1 instead of 2:1               caught      failing: C01
  M6   output limiter disarmed (transparent passthrough)    caught      failing: E03, E04
  M7   crossover pair skewed: HP corner 1.2x LP at 1200 Hz  caught      failing: S01, S02, S03, S04
  M8   reduction ceiling trimmed 18 dB -> 16 dB             caught      failing: C01, C02, C04

8/8 mutants caught
exit code 0
```

## Standards (shape only)

IEC 60118-0 / IEC 60118-15 style thinking shapes the *measurements*: the
tone-burst stimuli for attack/release timing, the steady-state input/output
curves per band, the dB-per-time release behaviour and the < 10 ms
total-latency target that hearing-aid measurement conventions care about.
ANSI S3.22 style thinking shapes the saturation-side view (a ceiling the
output cannot exceed, gain curves measured against input level). This project
does not claim compliance with IEC 60118, ANSI S3.22 or any other standard,
and no performance, clinical or fitness-for-sale claim is made for any real
device.

## Design notes and limitations

- The exact power sum costs rejection: each band's skirt is 12 dB/oct, so a
  band is only ~7-12 dB down at its neighbours' centres (S01's worst
  neighbour-centre response -7.1 dB). Real aids often use higher-order or
  parametric crossovers; here the overlap is handled by independent per-band
  AGC loops (C06: a full-scale bass tone shifts the treble gain 0.0000 dB).
- The IIR tree is not linear phase: per-band group delay runs up to 2.82 ms
  and is accounted in the latency budget, not equalised.
- `HearingAidPipeline.process()` is a whole-block call: the envelope detectors
  carry their state between calls, but the input/band filter states reset per
  call. The streaming-equals-batch property is validated at the filter level
  with carried state (S04, bit-identical 777-sample blocks); a real aid would
  carry every SOS state across blocks.
- The NAL-R prescription, the audiogram, the 0 dBFS <-> 100 dB SPL mapping and
  the scene levels are design shapes on synthetic audio - a fitting would
  come from an audiological context this project deliberately does not model.
- Check limits (edge tolerance 0.6 dB, attack 30 % / release 10 %, I/O 0.15 dB,
  ratio slope 0.03, knee windows) are disclosed tuning choices; the checks are
  analytic or use fixed probe levels, and the noise scenes use seeds
  8110-8113 - the design block 8090-8099 was never touched.
- Corrected during the verification pass: the reduction-ceiling level (C04)
  was originally computed as T + W/2 + D_max/s = -6 dBFS env; the reduction
  actually saturates where the above-knee line reaches D_max, i.e.
  T + D_max/s = -10.0 dBFS env (the old formula double-counted the 2 dB the
  knee has already produced at its upper edge). The law itself
  (`gain_reduction_db`) was always correct; only the reported level was.

## Credits

Author: Shon Zinger. AI assistance: Claude (Anthropic) - one session built the
`hearing_dsp` package and the validation script; a second, independent session
wrote the 70-test suite and the 8-mutant negative gate, corrected the
reduction-ceiling metric, regenerated every evidence log and number-checked
this README against docs/*.log. Everything is simulated; "(simulated, open
source)" applies throughout.
