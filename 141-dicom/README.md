# 141 - DICOM-shaped spatial filter and PHI scrubber (synthetic slices)

## In plain words

**How do you smooth a synthetic scan without blurring an important boundary?**

1. The program averages neighboring pixels with greater weight near the center. A second operation finds places where intensity changes sharply.
2. It adds detail back on the bright side of selected edges. A separate metadata check limits which fields survive the example export.
3. Compare a row that crosses a boundary with a row through a uniform region. The useful combination is less variation in the flat area and a clear transition at the edge.

**[Open the interactive 3D view and traces ↗](https://shonzinger-spec.github.io/ee-portfolio/#141)**

Height represents synthetic CT values across eight sampled rows of one slice. Gold marks the selected row.

[![Synthetic CT image enhancement · Synthetic CT and Smoothed · Column (px)](../docs/motion/141.gif)](https://shonzinger-spec.github.io/ee-portfolio/#141)

## Simulation output

![Ct enhancement](docs/img/ct_enhancement.png)

![Gaussian sobel edge](docs/img/gaussian_sobel_edge.png)

![Mri enhancement](docs/img/mri_enhancement.png)

## Design and test details

- **What it is:** a dependency-light Python utility for 2-D grayscale arrays shaped like CT or MRI pixel matrices and a DICOM-shaped metadata dictionary. It smooths tissue noise with an adjustable Gaussian, finds bone boundaries with Sobel gradients, sharpens only the high-intensity side of those boundaries, and runs a strict metadata anonymization loop.
- **Why it matters:** a PACS-side image utility has two failure modes that matter: a smoothing filter that quietly moves the anatomy it is supposed to preserve, and a "de-identified" export that still carries a name in an obscure tag, a comment, or a nested value. This project makes both explicit: the Gaussian and Sobel kernels are hand-written and hand-checked, and metadata is treated as default-deny - only listed technical tags survive.
- **What was done:** I built the filtering path from first principles in Python - a direct 2-D convolution with explicit zero/replicate/reflect padding, a separable Gaussian whose radius is `ceil(3 sigma)` and whose weights sum to one, Sobel `Gx/Gy` with magnitude and direction, and a bone-side enhancement `S = B + a*M*1[B >= T, M >= Mmin]`. The synthetic slices are analytic ellipsoid tissue/bone phantoms with CT Hounsfield-ish levels and seeded Gaussian detector noise, and an MRI-*shaped* magnitude array with seeded Rician noise. The metadata is a from-scratch `(group,element) -> {VR,value}` dictionary scrubbed by a DICOM-PS3.15-basic-shaped checklist with an HMAC-SHA256 pseudonym. The evidence is a 25-check validation script, 50 unit/regression tests, and six isolated mutants that the checks must catch.
- **Headline result:** the Gaussian kernel sums to within 1.11e-16 of 1, the full 2-D Gaussian matches the separable implementation to 8.88e-15 across all three boundary modes, an 8-unit analytic step gives Sobel `Gx=4` at the two edge samples, and a symmetric blur moves a 1000-HU step-edge centroid by 0 px. On the seeded CT slice, uniform-tissue PSNR improves 41.063 -> 54.876 dB (+13.813 dB) while whole-slice PSNR falls 40.947 -> 24.452 dB - the documented cost of smoothing high-contrast bone. The scrub removes 13 identity/private/comment tags, leaves zero source PHI strings in a deep search, retains 13 technical tags exactly, and replaces PatientID with a deterministic HMAC pseudonym; every invalid image, kernel, sigma, or configuration tested raises instead of returning approximate output.
- **Try it:** `python3 main.py`

Everything is simulation. The slices, patient identifiers, dates, UIDs and scanner settings are synthetic; there are no real DICOM files and no real patient data. The pseudonym key is public on purpose and is not a secret, a security control, or a production de-identification design. No hardware, clinical use, PACS integration, or DICOM/HIPAA compliance claim is made.

| Item | Value |
|---|---|
| Arrays | 2-D float64 `pixel_intensity`, CT in HU-shaped units, MRI-shaped array in arbitrary units; NaN/Inf and non-planar input rejected |
| Phantoms | analytic ellipsoid tissue/bone slices, 128x128, `slice_thickness_mm=2.5`, `pixel_spacing_mm=(0.75,0.75)`; CT clean levels -1000 air, 25/38 soft tissue, -85 fat, 65 muscle, 5 ventricle, 850 dense focus, 1200 bone HU; MRI-shaped clean levels 0-850 arbitrary |
| Noise | CT additive Gaussian sigma 20 HU, seed 8120; MRI-shaped Rician sigma 18 per quadrature, seed 8121; design seeds 8090-8099 forbidden and unused |
| Gaussian | `g[x] = exp(-x^2/(2 sigma^2))/sum(g)`, `radius = ceil(3 sigma)`, sigma 1.25 px -> 9 taps, |sum-1| = 1.11e-16; full 2-D vs rows-then-columns worst |delta| 8.88e-15 in zero/replicate/reflect modes |
| Sobel | hand 3x3 convolution kernels divided by 8; magnitude `hypot(Gx,Gy)`, direction `atan2(Gy,Gx)`; 8-unit step -> `Gx=4` at both edge samples, direction 0; rotated step -> `Gy=4`, direction pi/2 |
| Enhancement | CT sigma 1.25 px, reflect, bone threshold 300 HU, edge gain 0.45, magnitude threshold 15 HU/px; MRI-shaped threshold 600 arbitrary, edge gain 0.35, magnitude threshold 12/px; `S = B + a*M` only where both predicates hold |
| Anonymization | default-deny allowlist; PatientName/Institution replaced, PatientID pseudonymized with `SIM-` + first 20 hex of HMAC-SHA256(context || ID), known answer `SIM-F58C8DDE5927D1A65DCE`; unknown/private tags removed; PHI in a retained value raises `PHILeakError` |
| Results | CT uniform-tissue PSNR 41.063 -> 54.876 dB (+13.813); whole-slice PSNR 40.947 -> 24.452 dB (-16.495); MRI-shaped tissue PSNR 33.347 -> 46.281 dB (+12.934); edge centroid 16.5 -> 16.5 px; 13 PHI/private tags removed, 0 PHI survivors, 13 technical tags retained, pixel-data max |delta| 0 |
| Edge cases | black/white and one-pixel slices flagged and finite; NaN/Inf/non-2-D/empty images rejected 4/4; even/NaN kernels and unknown boundary rejected 3/3; invalid sigma rejected 5/5; empty metadata returns `EMPTY_METADATA`; missing PatientID flagged, never invented; 12 invalid configs rejected |

## Quick start

Python 3 with numpy and matplotlib (pytest for the tests). No DICOM library, imaging library or hardware is needed.

```
pip install -r requirements.txt
python3 main.py                  # 25 checks, metrics, figures in docs/img/
python3 -m pytest                # 50 hand-computed unit/regression tests
python3 tools/negative_gate.py   # six broken safeguards that checks must catch
```

The library on its own:

```python
import numpy as np
from dicom_sim import EnhancementConfig, synthesize_slice, process_synthetic_slice

KEY = b"a demonstration key of >=16 bytes"
config = EnhancementConfig(kernel_sigma_px=1.25, bone_threshold_intensity=300.0)
slice_data = synthesize_slice("CT", 8120, size_px=128)
result = process_synthetic_slice(slice_data, config, KEY)
print(result.enhancement.status_flags, result.anonymization.removed_tags)
# main.py's configuration header has every frozen constant and seed
```

## Engineering why

The three filters buy different things and are checked differently. The Gaussian is separable because a 2-D convolution is `O(k^2)` per pixel while two 1-D passes are `O(k)`; the code proves the equivalence rather than assuming it (G03), and uses `ceil(3 sigma)` because beyond that radius the unnormalized weights are negligible while an unbounded kernel would silently scale with sigma. Sobel is deliberately written as a convolution, not a black-box "edge detector": dividing by 8 makes an 8-unit step give `Gx=4` at each of the two adjacent samples, so the analytic-gradient check is a real hand-check rather than a round number. The enhancement only adds the edge signal on the high-intensity side of the bone threshold because a symmetric "sharpen everything" overlay would brighten soft tissue next to bone too; the mask arithmetic is tested with a hand-computed 2x2 case.

The anonymization loop fails closed. It does not try to recognize PHI semantically: it allows only named technical tags, removes everything else - including private creators, comments, dates, UIDs and nested text - replaces identity fields, and then deep-searches all remaining strings for every source term from removed or replaced tags. If a scanner or future editor writes a name into a retained technical value, `PHILeakError` stops the result rather than returning a "probably de-identified" dictionary. The keyed pseudonym remains deterministic so a teaching pipeline can link two synthetic slices, and the key is disclosed as public.

## Verification

Each block below is copied from the log named above it, produced by the command shown (run 2026-12-13 on macOS). Everything is simulated; no hardware was built and no real DICOM or patient data was used.

### Validation script (main.py)

`python3 main.py` (docs/main_py.log). Exit code 0 means every check passed.

```
$ python3 main.py   # 2026-12-13, Python 3.13.2, numpy 2.2.6, matplotlib 3.10.8, pytest 9.0.2
DICOM spatial filter + PHI scrubber 141 - main.py (simulated, open source; no real DICOM/patient data)
Configuration
  slices: analytic CT/MRI-shaped 128x128; slice_thickness_mm=2.5; pixel_spacing_mm=(0.75,0.75)
  noise: CT Gaussian sigma=20 HU; MRI-shaped Rician sigma=18 arbitrary units/quadrature
  CT filter: sigma=1.25 px, radius=ceil(3 sigma), boundary=reflect, bone threshold=300.0 HU, edge gain=0.45, magnitude threshold=15.0 HU/px
  MRI-shaped filter: sigma=1.25 px, boundary=reflect, rim threshold=600.0 arbitrary, edge gain=0.35, magnitude threshold=12.0/px
  Sobel: hand 3x3 convolution kernels /8; magnitude=hypot(Gx,Gy), direction=atan2(Gy,Gx)
  metadata: default-deny allowlist; HMAC-SHA256 PatientID pseudonym; public demonstration key
  seeds: CT=8120, MRI=8121; design seeds 8090-8099 forbidden and unused
  tolerances: separability=2e-12, edge shift=0.02 px, minimum PSNR gain=0.5 dB

  C01 Synthetic CT physical values and repeatability           CT clean range -1000..1200 HU; Gaussian noise sigma 20 HU; seed 8120 repeats bit-for-bit PASS
METRIC ct_clean_range_hu 2200
  C02 Synthetic MRI-shaped magnitude model                     MRI-shaped magnitude pixels are non-negative arbitrary units; Rician noise sigma 18 per quadrature; seed 8121 repeats PASS
METRIC mri_clean_range_au 850
  G01 Gaussian equation, truncation and DC normalization       sigma 0.5 hand weights exp(-2x^2), radius ceil(3 sigma); sigma 1.25 -> 9 taps; |sum-1| 1.11e-16 <= 2e-15 PASS
METRIC gaussian_kernel_sum_error 1.11e-16
  G02 Direct 2-D convolution hand known answer                 2x2 image, non-symmetric 3x3 kernel; hand zero-pad result [[23.0, 33.0], [53.0, 63.0]] PASS
  G03 Full 2-D Gaussian equals separable implementation        outer-product 2-D convolution == rows-then-columns in all 3 boundary modes; worst |delta| 8.88e-15 <= 2e-12 PASS
METRIC separable_max_abs_error 8.88178e-15
  G04 Zero/replicate/reflect boundary known answers            1x2 hand pads: reflect [1 2|1 2|1 2], replicate [1 1|1 2|2 2], zero [0|1 2|0] PASS
  G05 Radius larger than one-pixel image axes                  1x1 and 1-pixel-wide images work with radius 6 > image extent; explicit flag PASS
  S01 Sobel analytic step gradients and directions             analytic 8-unit step -> Gx=4 at both edge samples, direction 0; rotated -> Gy=4, pi/2 PASS
  S02 Bone-side sharpening hand arithmetic                     hand mask [[0,1],[1,0]]; S=B+0.5*M*mask -> [[100,410],[515,100]] PASS
  P01 CT tissue PSNR gain and whole-slice edge trade-off       CT uniform-tissue PSNR 41.063 -> 54.876 dB (+13.813); whole-slice PSNR 40.947 -> 24.452 dB (-16.495) exposes the high-contrast edge cost PASS
METRIC ct_tissue_psnr_noisy_db 41.0626
METRIC ct_tissue_psnr_blurred_db 54.8757
METRIC ct_tissue_psnr_improvement_db 13.8131
METRIC ct_psnr_noisy_db 40.9471
METRIC ct_psnr_blurred_db 24.4517
METRIC ct_whole_slice_psnr_change_db -16.4954
  P02 Symmetric blur does not translate the bone edge          1000-HU vertical bone step: Sobel centroid 16.500000 -> 16.500000 px; |shift| 0 <= 0.02 px PASS
METRIC edge_location_before_px 16.5
METRIC edge_location_after_px 16.5
METRIC gaussian_edge_shift_px 0
  P03 CT enhancement is restricted to active bone-side edges   CT bone-side mask has 2251 pixels; outside-mask max change 0; mean active-edge addition 92.812 HU PASS
METRIC ct_active_boundary_pixels 2251
METRIC ct_mean_bone_edge_addition_hu 92.8123
  P04 MRI-shaped Gaussian smoothing improves PSNR              MRI-shaped uniform-tissue PSNR 33.347 -> 46.281 dB (+12.934); whole-slice change -8.013 dB; arbitrary units, not HU PASS
METRIC mri_tissue_psnr_noisy_db 33.3468
METRIC mri_tissue_psnr_blurred_db 46.2808
METRIC mri_tissue_psnr_improvement_db 12.934
METRIC mri_psnr_noisy_db 31.6018
METRIC mri_psnr_blurred_db 23.5888
METRIC mri_whole_slice_psnr_change_db -8.01297
  A01 Strict identity/private/comment scrub and deep PHI search default-deny scrub removed 13 tags incl. dates, UIDs, comment and private note; deep PHI survivor count 0 PASS
METRIC phi_tags_removed 13
METRIC phi_survivor_count 0
  A02 Keyed pseudonym known answer and key separation          HMAC-SHA256 known answer SIM-F58C8DDE5927D1A65DCE; deterministic repeat; different key -> different ID PASS
  A03 Re-run stability and pixel/source non-mutation           two complete runs produce identical scrubbed dictionaries; source metadata and pixels unchanged PASS
METRIC anonymization_pixel_max_abs_delta 0
  A04 Technical acquisition and geometry tags survive exactly  13 technical tags retained exactly: kVp, slice thickness mm, pixel spacing mm, geometry, window and rescale tags PASS
METRIC retained_technical_tag_count 13
  E01 All-black/all-white status and finite output             all-black and all-white slices remain finite and unchanged; CONSTANT_INPUT flagged PASS
  E02 NaN/Inf/non-2-D/empty pixels fail explicitly             NaN, Inf, 1-D and empty images: 4/4 explicit errors PASS
METRIC invalid_images_rejected 4
  E03 Even/nonfinite kernels and invalid boundaries fail       even kernel, NaN kernel and unknown boundary: 3/3 rejected PASS
METRIC invalid_kernel_cases_rejected 3
  E04 Invalid Gaussian sigma values fail                       zero/negative/too-large/NaN/non-numeric sigma: 5/5 rejected PASS
METRIC invalid_sigmas_rejected 5
  E05 Empty metadata and missing PatientID statuses            empty tag dictionary returns EMPTY_METADATA; absent PatientID is flagged, not invented PASS
  E06 PHI in a retained technical value fails closed           PHI injected into a retained technical value triggers PHILeakError; no unsafe result returned PASS
  D01 Determinism and forbidden design-seed exclusion          filter is bit-deterministic; seed changes pixels; forbidden design seeds rejected 10/10 PASS
METRIC forbidden_design_seeds_rejected 10
  V01 Enhancement configuration validation                     invalid enhancement configurations rejected 12/12 PASS
METRIC invalid_configs_rejected 12

25/25 checks passed
figures written to docs/img/ (3 PNG files)
exit code 0
```

### Unit and regression tests

`python3 -m pytest -v` (docs/pytest.log). The 50 tests use hand-computed
references: Gaussian weights at sigma 0.5/0.25, the `ceil(3 sigma)` tap
count, a non-symmetric 3x3 zero-pad convolution, impulse-response
orientation, separability in all boundary modes, one-pixel-axis behavior,
analytic Sobel steps, the enhancement mask arithmetic, known HMAC
pseudonyms, recursive PHI detection, default-deny tag decisions, phantom
repeatability, pipeline non-mutation, and hand-valued MSE/PSNR/centroid
metrics.

```
$ python3 -m pytest -v   # 2026-12-13, Python 3.13.2, numpy 2.2.6, matplotlib 3.10.8, pytest 9.0.2
============================= test session starts ==============================
platform darwin -- Python 3.13.2, pytest-9.0.2, pluggy-1.6.0
rootdir: /Users/shonzinger/Career/ee-portfolio-projects/141-dicom
configfile: pytest.ini
testpaths: tests
plugins: asyncio-1.4.0, anyio-4.13.0
asyncio: mode=Mode.STRICT, debug=False, asyncio_default_fixture_loop_scope=None, asyncio_default_test_loop_scope=function
collected 50 items

tests/test_enhancement.py .........                                      [ 18%]
tests/test_image_ops.py ..............                                   [ 46%]
tests/test_metadata.py ............                                      [ 70%]
tests/test_metrics.py .....                                              [ 80%]
tests/test_phantom_pipeline.py ..........                                [100%]

============================== 50 passed in 0.14s ==============================
exit code 0
```

### Negative gate

`python3 tools/negative_gate.py` (docs/negative_gate.log). Six mutants, one
per safeguard: the metadata allowlist, keyed pseudonym, separable Gaussian
path, boundary convention, Gaussian DC normalization, and Sobel operator.
Each patch changes only its target; a crash is reported separately and does
not count as caught. Failing-check lists are empirical.

```
$ python3 tools/negative_gate.py   # 2026-12-13, Python 3.13.2, numpy 2.2.6, matplotlib 3.10.8, pytest 9.0.2
DICOM spatial filter + PHI scrubber 141 - negative gate (each mutant breaks one safeguard)
baseline: all checks pass
  M1  metadata allowlist opened to identity tags       caught     failing: A01, A03, A04
  M2  pseudonym replaced by a constant non-keyed ID    caught     failing: A02
  M3  Gaussian column convolution pass removed         caught     failing: G03
  M4  boundary mode forced to replicate                caught     failing: G02, G04
  M5  Gaussian DC normalization removed                caught     failing: G01, G05, P01, P04, E01
  M6  vertical Sobel operator zeroed                   caught     failing: S01

6/6 mutants caught
exit code 0
```

## Standards (shape only)

DICOM PS3.15 de-identification thinking shapes the *metadata checklist*:
identity attributes are removed or replaced, technical acquisition attributes
may be retained, and private or unlisted attributes are removed by default.
The HIPAA Safe Harbor identifier list shapes the kinds of fixture strings
planted in the synthetic metadata (names, IDs, dates, addresses, UIDs,
comments). The tag keys use DICOM `(group,element)` numbering for the
metadata model only. This project does not claim DICOM conformance, PS3.15
or HIPAA compliance, production de-identification safety, clinical validity,
or fitness for any real PACS, scanner or patient workflow.

## Design notes and limitations

- The pixel path is a teaching model, not a medical image library. `main.py`
  uses 128x128 arrays so the whole validation run stays fast; real CT/MRI
  preprocessing would need actual pixel data models, rescale handling, volume
  context and performance work that are out of scope here.
- The "CT" levels are Hounsfield-*shaped* values and the "MRI" array is a
  magnitude-shaped phantom in arbitrary units. The bright rim is a geometric
  test feature, not a claim about cortical-bone MR contrast.
- The PSNR improvement is intentionally regional. Smoothing improves uniform
  tissue but damages high-contrast edges, so the whole-slice PSNR drop is
  reported next to the regional gain instead of hidden.
- The PHI scanner is a regression scanner over known source strings, not a
  semantic PHI recognizer. Its primary guard is default-deny tag handling;
  the deep search is the second line. It collects full strings and
  alphanumeric components of at least four characters, so a shorter source
  identifier could evade the deep search even though the tag carrying it is
  still removed by default.
- The deep PHI search covers metadata only. Burned-in pixel annotations -
  the territory DICOM flags with a Burned In Annotation attribute - are not
  scanned or redacted because the synthetic arrays contain no text; a real
  exporter would need a separate pixel-annotation policy.
- `anonymization_pixel_max_abs_delta` is a tripwire that the scrubbing path
  never touches pixels, not a strong independent guarantee; the source
  non-mutation assertion in A03 is the direct check.
- Regional PSNR uses the whole-slice intensity range for both the before and
  after values, so its delta is a consistent regional comparison rather than
  an absolute regional dynamic range.
- The pseudonym key is a public demonstration constant. Deterministic
  pseudonymization with a published key provides no confidentiality; a real
  system would need key custody, policy, audit and threat modelling outside
  this project.
- Check tolerances (Gaussian sum 2e-15, separability 2e-12, edge shift
  0.02 px, minimum regional PSNR gain 0.5 dB) are disclosed design choices.
  Headline seeds 8120/8121 are outside the forbidden design block 8090-8099.

## Credits

Author: Shon Zinger. AI assistance: Claude (Anthropic) - the initial session
built the first draft of the package and validation checks; the main session
audited that draft, corrected its test suite, added the negative gate and
README, and regenerated every evidence log. Everything is simulated;
"(simulated, open source)" applies throughout.
