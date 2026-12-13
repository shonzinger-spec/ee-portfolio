"""Compression law on hand-computed points (threshold, knee, ratio, ceiling),
NAL-R prescriptive gains against the published table, the gain lookup table,
and the output limiter's ceiling, instant attack and release."""

import numpy as np
import pytest

from hearing_dsp import (
    GainComputer, OutputLimiter, amplitude_for_dbfs, gain_reduction_db,
    knee_ceiling_level_db, nal_r_target_gain_db, nalr_k_db, one_pole_coeff,
    validate_law_params,
)

FS = 16000.0
# the design law: threshold -46 dBFS, 8 dB soft knee, 2:1, 18 dB ceiling
T, W, R, DMAX = -46.0, 8.0, 2.0, 18.0
CENTERS = (106.0660, 212.1320, 424.2641, 848.5281, 1697.0563, 3394.1125,
           6196.7734)
AUDIOGRAM = (20.0, 20.0, 25.0, 30.0, 35.0, 45.0, 55.0)


def test_gain_reduction_hand_points():
    """The law by hand (slope s = 1 - 1/2 = 0.5, half-knee 4 dB):
    below T - W/2 zero; in the knee s (L - T + 4)^2 / 16 (so -48 dBFS gives
    0.5 x 4/16 = 0.125 dB, -46 gives 0.5 dB, -44 gives 1.125 dB); above the
    knee s (L - T) (-30 gives 8 dB); capped at 18 dB from -10 dBFS up."""
    levels = (-60.0, -50.0, -48.0, -46.0, -44.0, -42.0, -30.0, -10.0, -6.0)
    want = (0.0, 0.0, 0.125, 0.5, 1.125, 2.0, 8.0, 18.0, 18.0)
    got = gain_reduction_db(np.asarray(levels), T, W, R, DMAX)
    for g, w in zip(got, want):
        assert g == pytest.approx(w, abs=1e-9)


def test_hard_knee_degenerate():
    """knee_width_db = 0 collapses the quadratic: zero at the threshold, then
    the pure s (L - T) line (0.5 dB per dB for 2:1) - hand points on a
    T = -30 dBFS law with a 40 dB ceiling."""
    law = gain_reduction_db(np.asarray([-30.0, -25.0, -10.0, 0.0]),
                            -30.0, 0.0, 2.0, 40.0)
    for g, w in zip(law, (0.0, 2.5, 10.0, 15.0)):
        assert g == pytest.approx(w, abs=1e-9)


def test_knee_slope_continuity_numeric():
    """dD/dL crosses the knee edges continuously: ~0 just below T - W/2 (the
    quadratic enters flat) and s = 0.5 just above T + W/2 - central
    differences on the analytic curve."""
    h = 1e-3
    for y0, want in ((-W / 2, 0.0), (W / 2, 1.0 - 1.0 / R)):
        d = (float(gain_reduction_db(T + y0 + h, T, W, R, DMAX))
             - float(gain_reduction_db(T + y0 - h, T, W, R, DMAX))) / (2 * h)
        assert d == pytest.approx(want, abs=1e-3)


def test_knee_ceiling_level_above_knee_hand():
    """Eq. 8, above-knee engagement: D reaches the 18 dB ceiling where
    s (L - T) = 18, i.e. L_c = T + D_max/s = -46 + 36 = -10 dBFS. The law is
    exactly at the ceiling there (18.00 dB) and strictly below it (17.75 dB)
    one dB earlier."""
    lc = knee_ceiling_level_db(T, W, R, DMAX)
    assert lc == pytest.approx(-10.0, abs=1e-9)
    assert float(gain_reduction_db(lc, T, W, R, DMAX)) == pytest.approx(18.0,
                                                                        abs=1e-9)
    assert float(gain_reduction_db(lc - 1.0, T, W, R, DMAX)) == pytest.approx(
        17.5, abs=1e-9)


def test_knee_ceiling_level_inside_knee_hand():
    """A small ceiling engages inside the knee, where the quadratic itself
    reaches D_max: L_c = T - W/2 + sqrt(2 W D_max / s).
    T = 0, W = 8, R = 2, D_max = 0.5: L_c = -4 + sqrt(16) = 0 dBFS, and the
    law gives exactly 0.5 dB there (0.28125 dB one dB lower). A second case,
    T = 0, W = 0.5, R = 4, D_max = 1: L_c = -0.25 + sqrt(4/3) = 0.90470."""
    lc = knee_ceiling_level_db(0.0, 8.0, 2.0, 0.5)
    assert lc == pytest.approx(0.0, abs=1e-9)
    assert float(gain_reduction_db(lc, 0.0, 8.0, 2.0, 0.5)) == pytest.approx(
        0.5, abs=1e-9)
    assert float(gain_reduction_db(lc - 1.0, 0.0, 8.0, 2.0, 0.5)) \
        == pytest.approx(0.28125, abs=1e-9)
    lc2 = knee_ceiling_level_db(0.0, 8.0, 2.0, 1.0)
    assert lc2 == pytest.approx(-4.0 + np.sqrt(32.0), abs=1e-9)
    assert float(gain_reduction_db(lc2, 0.0, 8.0, 2.0, 1.0)) == pytest.approx(
        1.0, abs=1e-9)
    # an above-knee engagement for contrast: T = 0, W = 0.5, R = 4, D_max = 1
    # (the knee alone yields only s W/2 = 0.1875 dB), so L_c = 1/0.75 = 1.3333
    lc3 = knee_ceiling_level_db(0.0, 0.5, 4.0, 1.0)
    assert lc3 == pytest.approx(1.0 / 0.75, abs=1e-9)
    assert float(gain_reduction_db(lc3 - 1.0, 0.0, 0.5, 4.0, 1.0)) \
        == pytest.approx(0.25, abs=1e-9)


def test_gain_computer_table_hand():
    """The lookup table maps envelope dB to linear gain = 10^((presc - D)/20):
    with 0 dB prescription, silence (-100 dBFS env) passes at 1.000, the
    threshold (-46) at 10^-0.025 = 0.944061, and anything from the ceiling
    level up at 10^-0.9 = 0.125893 (18 dB of reduction); out-of-range levels
    clip to the grid ends."""
    comp = GainComputer(np.array([0.0]), T, W, R, DMAX)
    for env_db, want in ((-100.0, 1.0), (-46.0, 0.944061),
                         (-10.0, 0.125893), (30.0, 0.125893),
                         (-500.0, 1.0), (500.0, 0.125893)):
        got = float(comp.gain_amplitude(0, np.array([env_db]))[0])
        assert got == pytest.approx(want, abs=1e-6), f"env {env_db}"


def test_gain_computer_prescriptive_offset():
    """The prescription rides on top of the law: +6 dB of NAL-R target turns
    the silence gain into 10^(6/20) = 1.995262 while the reduction part is
    unchanged."""
    comp = GainComputer(np.array([6.0]), T, W, R, DMAX)
    assert float(comp.gain_amplitude(0, np.array([-100.0]))[0]) \
        == pytest.approx(10 ** 0.3, abs=1e-6)
    assert float(comp.gain_amplitude(0, np.array([30.0]))[0]) \
        == pytest.approx(1.995262 * 10 ** -0.9, abs=1e-6)
    with pytest.raises(ValueError):
        comp.gain_amplitude(1, np.array([0.0]))      # band index out of range


def test_nalr_k_table_points_and_clamps():
    """k(f) passes through the published points (250:-17, 500:-8, 1k:+1,
    2k:-1, 4k:-2, 6k:-2 dB), clamps outside the table, and refuses f <= 0."""
    for f, want in ((250.0, -17.0), (500.0, -8.0), (1000.0, 1.0),
                    (2000.0, -1.0), (4000.0, -2.0), (6000.0, -2.0),
                    (100.0, -17.0), (8000.0, -2.0)):
        assert nalr_k_db(f) == pytest.approx(want, abs=1e-12), f"{f} Hz"
    with pytest.raises(ValueError):
        nalr_k_db(0.0)
    with pytest.raises(ValueError):
        nalr_k_db(-50.0)


def test_nalr_k_interpolation_hand():
    """Between table points k is linear in log2(f): 353.55339 Hz is exactly
    half an octave above 250 Hz, so k = -17 + 0.5 x 9 = -12.5; 424.2641 Hz
    (band 3's centre) gives -17 + 9 x log2(1.697056) = -10.1327."""
    assert nalr_k_db(353.55339) == pytest.approx(-12.5, abs=1e-6)
    assert nalr_k_db(424.2641) == pytest.approx(-10.1327, abs=1e-4)


def test_nal_r_target_gains_hand():
    """NAL-R by hand on the synthetic audiogram: x = 0.05 x mean(25, 30, 35)
    = 1.5 dB (the 0.5/1/2 kHz reference frequencies land on band centres
    424.26/848.53/1697.06 Hz), then gain = x + 0.31 HL + k(f) per band:
    -9.30, -9.30, -0.88, +9.67, +11.82, +13.69, +16.55 dB. The +16.55 dB top
    band is the "+16.6 dB" main.py quotes for the whisper boost."""
    gains = nal_r_target_gain_db(AUDIOGRAM, CENTERS)
    want = (-9.30, -9.30, -0.88, 9.67, 11.82, 13.69, 16.55)
    for g, w in zip(gains, want):
        assert g == pytest.approx(w, abs=0.01)
    assert float(gains[-1]) == pytest.approx(16.55, abs=0.005)


def test_nal_r_target_rejects():
    """Audiogram values outside [0, 120] dB HL, non-positive centres, length
    mismatches and empty inputs are refused."""
    with pytest.raises(ValueError):
        nal_r_target_gain_db((-5.0,) * 7, CENTERS)
    with pytest.raises(ValueError):
        nal_r_target_gain_db((130.0,) * 7, CENTERS)
    with pytest.raises(ValueError):
        nal_r_target_gain_db((20.0,) * 7, (0.0,) * 7)
    with pytest.raises(ValueError):
        nal_r_target_gain_db((20.0,) * 6, CENTERS)
    with pytest.raises(ValueError):
        nal_r_target_gain_db((), ())


def test_validate_law_params_rejects():
    """Negative knee, sub-unity ratio, negative ceiling, and a non-finite
    threshold are refused; the degenerate-but-valid knee 0 / ratio 1 / ceiling
    0 combination passes."""
    for args in ((T, -1.0, R, DMAX), (T, W, 0.5, DMAX), (T, W, R, -3.0),
                 (float("nan"), W, R, DMAX)):
        with pytest.raises(ValueError):
            validate_law_params(*args)
    validate_law_params(0.0, 0.0, 1.0, 0.0)


def test_output_limiter_holds_ceiling_on_sine():
    """A 0.9 full-scale sine cannot exceed the -1 dBFS ceiling (amplitude
    10^-0.05 = 0.891251); the limiter reports engagement and its 2 ms / 32
    sample look-ahead delay."""
    lim = OutputLimiter(-1.0, 60.0, 2.0, FS)
    t = np.arange(int(0.5 * FS)) / FS
    y, info = lim.process(np.sin(2 * np.pi * 200.0 * t))
    ceiling = 10 ** (-1.0 / 20.0)
    assert float(np.max(np.abs(y))) <= ceiling * 1.001
    assert info["engaged"] is True
    assert info["delay_samples"] == 32
    assert info["max_reduction_db"] > 0.1


def test_output_limiter_catches_single_sample_spike():
    """A lone full-scale sample is caught exactly by the max-hold: the output
    peak equals the ceiling amplitude to float precision (instant attack),
    and nothing precedes it."""
    lim = OutputLimiter(-1.0, 60.0, 2.0, FS)
    x = np.zeros(9600)
    x[1000] = 1.0
    y, info = lim.process(x)
    assert float(np.max(np.abs(y))) == pytest.approx(10 ** (-0.05), abs=1e-9)
    assert info["engaged"] is True
    assert float(np.max(np.abs(y[:1000]))) == 0.0


def test_output_limiter_release_recovers():
    """After the spike the gain releases back up: with a 60 ms tau, 8.5 s of
    wait leaves less than 0.05 dB of reduction on the tail."""
    lim = OutputLimiter(-1.0, 60.0, 2.0, FS)
    x = np.zeros(int(9.0 * FS))
    x[1000] = 1.0
    _y, info = lim.process(x)
    assert info["reduction_db"][-1] < 0.05


def test_output_limiter_rejects_bad_params():
    """Ceiling outside [-20, 0] dBFS, a non-positive release and a look-ahead
    outside [0, 10] ms are all refused."""
    for ceiling, release, la in ((3.0, 60.0, 2.0), (-25.0, 60.0, 2.0),
                                 (-1.0, 0.0, 2.0), (-1.0, 60.0, 20.0)):
        with pytest.raises(ValueError):
            OutputLimiter(ceiling, release, la, FS)
