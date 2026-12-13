"""The pipeline assembly: input guard, configuration validation, latency
budget, status flags, silence/DC/NaN behaviour, determinism and the
rate-independent re-derivation."""

import numpy as np
import pytest

from hearing_dsp import (
    CompressorConfig, DEFAULT_AUDIOGRAM_DB_HL, HARD_GUARD, HearingAidPipeline,
    RAIL, Status, lookahead_samples, one_pole_coeff, pipeline_for_fs,
    sanitize_input, single_impulse,
)

FS = 16000.0
PIPE = HearingAidPipeline(CompressorConfig())
CENTERS = PIPE.centers_hz
PRESC = PIPE.prescriptive_gain_db


def test_sanitize_input_hand():
    """NaN and Inf become exact zeros (counted), samples beyond the +/-1 rails
    are clamped (counted), everything else passes through untouched; a
    non-positive ADC rail is refused."""
    clean, n_nonfinite, n_clipped = sanitize_input(
        np.array([0.5, np.nan, np.inf, 2.0, -3.0]))
    assert np.array_equal(clean, np.array([0.5, 0.0, 0.0, 1.0, -1.0]))
    assert n_nonfinite == 2
    assert n_clipped == 2
    with pytest.raises(ValueError):
        sanitize_input(np.zeros(3), rail=-1.0)
    with pytest.raises(ValueError):
        sanitize_input(np.zeros(3), rail=0.0)


def test_invalid_parameters_raise_valueerror():
    """Every impossible configuration raises ValueError at construction - the
    same contract main.py's V01 pins, listed independently here (each case
    names the field it abuses)."""
    cases = {
        "fs 0": lambda: CompressorConfig(fs_hz=0.0),
        "edges reversed": lambda: CompressorConfig(band_edges_hz=(300.0, 150.0)),
        "edge 0": lambda: CompressorConfig(band_edges_hz=(0.0, 300.0)),
        "edge near Nyquist": lambda: CompressorConfig(band_edges_hz=(7500.0,)),
        "duplicate edges": lambda: CompressorConfig(band_edges_hz=(150.0, 150.0)),
        "hpf 0": lambda: CompressorConfig(input_hpf_hz=0.0),
        "hpf above band": lambda: CompressorConfig(input_hpf_hz=9000.0),
        "lookahead negative": lambda: CompressorConfig(lookahead_ms=-1.0),
        "attack 0": lambda: CompressorConfig(attack_ms=0.0),
        "release negative": lambda: CompressorConfig(release_ms=-5.0),
        "knee negative": lambda: CompressorConfig(knee_width_db=-1.0),
        "ratio 0.5": lambda: CompressorConfig(comp_ratio=0.5),
        "max reduction negative":
            lambda: CompressorConfig(max_gain_reduction_db=-3.0),
        "limiter ceiling above 0":
            lambda: CompressorConfig(limiter_ceiling_dbfs=3.0),
        "limiter ceiling below -20":
            lambda: CompressorConfig(limiter_ceiling_dbfs=-25.0),
        "limiter release 0":
            lambda: CompressorConfig(limiter_release_ms=0.0),
        "limiter lookahead 20":
            lambda: CompressorConfig(limiter_lookahead_ms=20.0),
        "audiogram wrong length":
            lambda: CompressorConfig(audiogram_db_hl=(20.0, 20.0)),
        "audiogram above 120":
            lambda: CompressorConfig(audiogram_db_hl=(20, 20, 25, 30, 35, 45,
                                                      130)),
        "fs 100 Hz": lambda: HearingAidPipeline(CompressorConfig(fs_hz=100.0)),
        "NAL-R negative HL": lambda: _nalr((-5.0,) * 7),
        "NAL-R zero centre": lambda: _nalr_center0(),
        "law ratio 0.5": lambda: _law_bad_ratio(),
        "ceiling for ratio 1": lambda: _ceiling_ratio1(),
        "edge pair at Nyquist":
            lambda: _pair(8000.0),
        "group delay at DC": lambda: _gd(0.0),
        "limiter release 0 direct": lambda: _limiter_bad(),
        "2-D input": lambda: PIPE.process(np.zeros((10, 2))),
        "block too short": lambda: PIPE.process(np.zeros(16)),
        "detector attack 0": lambda: _detector(0.0),
        "detector fs 0": lambda: _detector_fs0(),
        "lookahead negative direct":
            lambda: lookahead_samples(-1.0, FS),
        "attack coeff tau 0": lambda: one_pole_coeff(0.0, FS),
    }
    for name, case in cases.items():
        with pytest.raises(ValueError):
            case()


def _nalr(hl):
    from hearing_dsp import nal_r_target_gain_db
    return nal_r_target_gain_db(hl, CENTERS)


def _nalr_center0():
    from hearing_dsp import nal_r_target_gain_db
    return nal_r_target_gain_db((20.0,) * 7, (0.0,) * 7)


def _law_bad_ratio():
    from hearing_dsp import gain_reduction_db
    return gain_reduction_db(0.0, 0.0, 8.0, 0.5, 18.0)


def _ceiling_ratio1():
    from hearing_dsp import knee_ceiling_level_db
    return knee_ceiling_level_db(0.0, 8.0, 1.0, 18.0)


def _pair(corner):
    from hearing_dsp import design_edge_pair
    return design_edge_pair(corner, FS)


def _gd(f):
    from hearing_dsp import band_group_delay_s
    return band_group_delay_s(PIPE.sections[0], f, FS)


def _limiter_bad():
    from hearing_dsp import OutputLimiter
    return OutputLimiter(-1.0, 0.0, 2.0, FS)


def _detector(attack_ms):
    from hearing_dsp import AttackReleaseDetector
    return AttackReleaseDetector(attack_ms, 100.0, FS)


def _detector_fs0():
    from hearing_dsp import AttackReleaseDetector
    return AttackReleaseDetector(5.0, 100.0, 0.0)


def test_block_size_and_shape_guards():
    """Blocks shorter than the look-ahead chain (48 + 32 + 16 = 96 samples)
    are refused; exactly 96 samples process; empty and 2-D blocks are
    refused."""
    assert PIPE.min_block_samples == 96
    with pytest.raises(ValueError):
        PIPE.process(np.zeros(95))
    res = PIPE.process(np.zeros(96))
    assert res.output.size == 96
    with pytest.raises(ValueError):
        PIPE.process(np.array([]))
    with pytest.raises(ValueError):
        PIPE.process(np.zeros((3, 4)))


def test_fs_mismatch_raises():
    """A 48 kHz block into the 16 kHz pipeline raises instead of resampling
    silently; the matching rate processes fine."""
    with pytest.raises(ValueError):
        PIPE.process(np.zeros(9600), fs_hz=48000.0)
    res = PIPE.process(np.zeros(9600), fs_hz=FS)
    assert res.output.size == 9600


def test_latency_budget_hand():
    """Budget = worst band group delay + 3 ms AGC look-ahead + 2 ms limiter
    look-ahead; the group delay sits in (1, 3.5) ms for this design."""
    budget = PIPE.latency_budget_ms()
    assert budget == pytest.approx(PIPE.max_band_group_delay_ms + 5.0,
                                   abs=1e-9)
    assert 1.0 <= PIPE.max_band_group_delay_ms <= 3.5


def test_silence_gain_is_exactly_prescriptive():
    """Digital silence sets the SILENCE flag and leaves every band's gain at
    the NAL-R prescription to float precision - silence is never amplified
    into noise."""
    res = PIPE.process(np.zeros(9600))
    assert res.status & Status.SILENCE
    assert res.status_name == "SILENCE"
    assert float(np.max(np.abs(res.band_gain_db - PRESC[:, None]))) <= 1e-9


def test_dc_offset_rejected():
    """0.4 full-scale of DC plus a tone: the 80 Hz input high-pass keeps the
    offset out of the AGC, the output DC residue stays under 1e-3, and the
    block never touches the rails (no CLIPPED_INPUT flag)."""
    t = np.arange(8000) / FS
    res = PIPE.process(0.4 + 0.05 * np.sin(2 * np.pi * 1000.0 * t))
    assert abs(float(np.mean(res.output))) <= 1e-3
    assert not (res.status & Status.CLIPPED_INPUT)


def test_nan_inf_replaced_and_flagged():
    """NaN + Inf in one block: both replaced, NONFINITE_INPUT set, output
    all-finite."""
    x = 0.3 * np.sin(2 * np.pi * CENTERS[3] * np.arange(8000) / FS)
    x[100] = np.nan
    x[200] = np.inf
    res = PIPE.process(x)
    assert res.status & Status.NONFINITE_INPUT
    assert res.n_nonfinite == 2
    assert res.n_clipped == 0
    assert bool(np.all(np.isfinite(res.output)))


def test_clipped_input_flagged_and_bounded():
    """A 1.5 full-scale tone is clamped at the rails, flagged, and the output
    still respects the limiter ceiling chain (<= 1.0)."""
    t = np.arange(8000) / FS
    res = PIPE.process(1.5 * np.sin(2 * np.pi * CENTERS[4] * t))
    assert res.status & Status.CLIPPED_INPUT
    assert res.n_clipped > 0
    assert float(np.max(np.abs(res.output))) <= 1.0


def test_determinism_bit_identical():
    """Two freshly built pipelines on the same seeded noise agree bit-for-bit
    in output and gain trajectories - no RNG anywhere in the DSP path."""
    x = np.random.default_rng(3).standard_normal(9600)
    a = HearingAidPipeline(CompressorConfig()).process(x)
    b = HearingAidPipeline(CompressorConfig()).process(x)
    assert np.array_equal(a.output, b.output)
    assert np.array_equal(a.band_gain_db, b.band_gain_db)


def test_impulse_latency_bounded():
    """Nothing leaves the pipeline before the impulse arrives, and the output
    peak lands within the stated budget (group delay + 5 ms look-aheads) plus
    1 ms of slack - the 10 ms hearing-aid style target holds."""
    res = PIPE.process(single_impulse(FS, -6.0))
    k0 = 100
    assert float(np.max(np.abs(res.output[:k0]))) == 0.0
    peak = int(np.argmax(np.abs(res.output[k0:k0 + 1500]))) + k0
    latency_ms = (peak - k0) / FS * 1e3
    assert latency_ms <= PIPE.latency_budget_ms() + 1.0
    assert latency_ms <= 10.0


def test_input_rms_hand():
    """input_rms_dbfs of a constant 0.5 block is 20 log10(0.5) = -6.0206
    dBFS, exactly."""
    res = PIPE.process(np.full(8000, 0.5))
    assert res.input_rms_dbfs == pytest.approx(-6.0205999, abs=1e-6)


def test_denormal_probe_flags():
    """A 1e-200 amplitude tone (~ -400 dBFS) drives the envelope states into
    the sub-floor decades: DENORMAL_FLUSH is set, flushes are counted, and the
    output stays finite."""
    x = 1e-200 * np.sin(2 * np.pi * 1000.0 * np.arange(3200) / FS)
    res = HearingAidPipeline(CompressorConfig()).process(x)
    assert res.status & Status.DENORMAL_FLUSH
    assert res.n_denormal_flush > 0
    assert bool(np.all(np.isfinite(res.output)))


def test_status_flag_names_in_definition_order():
    """status_name joins the set flags with '|' in IntFlag definition order:
    a clamped, non-finite block reads CLIPPED_INPUT|NONFINITE_INPUT."""
    x = np.full(8000, 0.5)
    x[100] = np.nan
    x[200] = 2.0
    res = PIPE.process(x)
    assert res.status_name == "CLIPPED_INPUT|NONFINITE_INPUT"
    assert res.n_nonfinite == 1 and res.n_clipped == 1


def test_pipeline_for_fs_rate_independence():
    """The same design re-derived at 24 kHz keeps every interior band centre
    (geometric means of the edges), moves only the top band's centre (it
    scales with Nyquist: sqrt(4800 x 12000) = 7589.47 Hz), and re-derives the
    5 ms attack coefficient as 1 - e^(-1/120) = 0.0082987."""
    p24 = pipeline_for_fs(24000.0)
    assert p24.centers_hz[:6] == CENTERS[:6]
    assert p24.centers_hz[6] == pytest.approx(np.sqrt(4800.0 * 12000.0),
                                              abs=0.01)
    assert p24.detectors[0].a_attack == pytest.approx(1.0 - np.exp(-1.0 / 120.0),
                                                      abs=1e-12)
    assert tuple(p24.config.band_edges_hz) == tuple(PIPE.config.band_edges_hz)


def test_default_audiogram_is_seven_bands():
    """The synthetic audiogram carries one value per band and stays inside the
    [0, 120] dB HL contract."""
    assert len(DEFAULT_AUDIOGRAM_DB_HL) == PIPE.n_bands == 7
    assert all(0.0 <= h <= 120.0 for h in DEFAULT_AUDIOGRAM_DB_HL)
    assert HARD_GUARD == 0.999 and RAIL == 1.0
