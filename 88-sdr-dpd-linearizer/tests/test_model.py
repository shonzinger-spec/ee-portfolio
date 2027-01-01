import csv
import json
import math
import subprocess
import sys
from dataclasses import replace

import numpy as np
import pytest

from dpd.linearizer import apply_dpd, fit_indirect_learning
from dpd.metrics import measure
from dpd.pa import MemoryPolynomialPA, am_am_am_pm, amplify, default_pa, drifted, memory_polynomial
from dpd.pipeline import adapt_indirect_learning, capture, evaluate_holdout, other_amplifier, robustness
from dpd.signal import OFDMConfig, generate_ofdm

PA = default_pa()
TRAIN = generate_ofdm(OFDMConfig(seed=5))
CHECK = generate_ofdm(OFDMConfig(seed=6, symbols=24))


def leakage(x):
    """Leakage measured another way: filter the whole signal at once and add up the power."""
    taper = np.sin(np.linspace(0, np.pi, len(x))) ** 4
    power = abs(np.fft.fft(x * taper)) ** 2
    f = np.fft.fftfreq(len(x)) * 256
    main = power[abs(f) <= 32].sum()
    return max(10 * math.log10(power[(s * f >= 38) & (s * f <= 98)].sum() / main) for s in (-1, 1))


def test_signal_is_repeatable_clean_and_at_the_requested_level():
    cfg = OFDMConfig(seed=9, drive_rms=0.3)
    x = generate_ofdm(cfg)
    assert np.sqrt(np.mean(abs(x)**2)) == pytest.approx(0.3)
    assert np.array_equal(x, generate_ofdm(cfg))
    assert not np.array_equal(x, generate_ofdm(replace(cfg, seed=10)))
    assert leakage(x) < -90
    assert measure(x, x).worst_aclr_db < -90


def test_signal_carries_its_data():
    # Undo one block: 60 tones of equal size, and nothing in the middle or outside.
    cfg = OFDMConfig(seed=9)
    block = np.fft.fft(generate_ofdm(cfg)[10*288+32:11*288])
    used = np.r_[1:29, 228:256]
    assert abs(block[used]).std() / abs(block[used]).mean() < 0.1
    assert abs(block[0]) < 0.1 * abs(block[used]).mean()
    prefix = generate_ofdm(cfg)[5*288:6*288]
    middle = slice(8, 24)
    a, b = prefix[:32][middle], prefix[256:288][middle]
    assert abs(np.vdot(a, b)) / np.linalg.norm(a) / np.linalg.norm(b) > 0.9


def test_leakage_matches_a_separate_measurement():
    for x in (amplify(TRAIN, PA), other_amplifier(TRAIN)):
        assert measure(x, TRAIN).worst_aclr_db == pytest.approx(leakage(x), abs=0.5)


def test_leakage_error_and_peaks_by_hand():
    n = np.arange(8192)
    main, low, high = (np.exp(2j*np.pi*k/256*n) for k in (10, -60, 60))
    r = measure(main + 0.1*low + 0.01*high, main)
    assert r.lower_aclr_db == pytest.approx(-20, abs=0.01)
    assert r.upper_aclr_db == pytest.approx(-40, abs=0.01)
    assert r.worst_aclr_db == r.lower_aclr_db
    assert r.evm_percent == pytest.approx(100 * math.sqrt(0.01 + 0.0001), abs=0.01)
    assert r.papr_db == pytest.approx(20*math.log10(1.11 / math.sqrt(1.0101)), abs=0.01)
    assert r.output_power_db == pytest.approx(10*math.log10(1.0101), abs=0.001)
    assert measure((2-1j)*main, main).evm_percent < 1e-6


def test_amplifier_by_hand():
    x = np.array([0.5, 0.2j, 0, 0], dtype=complex)
    pa = MemoryPolynomialPA((1, 3), ((1.0+0j, 0.25j), (-0.4+0j, 0.1+0j)))
    f1, f3 = 0.25j, 0.1
    expected = [0.5 - 0.4*0.125, 0.2j - 0.4*0.008j + f1*0.5 + f3*0.125, f1*0.2j + f3*0.008j, 0]
    assert memory_polynomial(x, pa) == pytest.approx(np.array(expected))
    assert memory_polynomial(x[:1], pa) == pytest.approx(np.array(expected[:1]))


def test_amplifier_runs_out_of_power():
    out, phase = am_am_am_pm(PA, np.array([0.1, 0.8, 1.0, 1.5, 3.0]))
    assert out[1] / 0.8 < out[0] / 0.1
    assert out[2] == out[3] == out[4]
    assert phase[1] != pytest.approx(phase[0])
    steady = amplify(np.full(20, 3*np.exp(0.4j)), PA)
    assert abs(steady[-1]) == pytest.approx(out[2])
    assert np.angle(steady[-1]) - 0.4 == pytest.approx(math.radians(phase[2]))


def test_fit_recovers_a_known_inverse():
    rng = np.random.default_rng(2)
    y = 0.3 * (rng.normal(size=3000) + 1j*rng.normal(size=3000))
    truth = MemoryPolynomialPA((1, 3, 5), ((1.1+0.1j, 0.05j, 0.01), (0.3-0.2j, 0.02, -0.01j), (0.1j, 0.03, 0.02)))
    u = memory_polynomial(y, truth)
    model = fit_indirect_learning(u[2:], y[2:], ridge=0)
    assert model.coefficients.reshape(3, 3).T == pytest.approx(np.array(truth.coefficients), abs=1e-9)
    quiet = y * 0.2
    assert apply_dpd(quiet, model) == pytest.approx(memory_polynomial(quiet, truth), abs=1e-9)
    assert abs(apply_dpd(20 * y, model)).max() == pytest.approx(1.0)


def test_later_rounds_fit_what_was_really_sent():
    # Measured without noise, each round must stay near the best one. Fitting the original
    # signal instead would undo the correction in every second round.
    _, history = adapt_indirect_learning(TRAIN, PA, capture_snr_db=200)
    levels = [h["training_worst_aclr_db"] for h in history]
    assert levels[0] > -40
    assert max(levels[1:]) < -60


def test_best_round_is_kept():
    for iterations in (1, 5):
        model, history = adapt_indirect_learning(TRAIN, PA, iterations=iterations, capture_snr_db=15, seed=3)
        best = min(h["training_worst_aclr_db"] for h in history)
        assert measure(amplify(apply_dpd(TRAIN, model), PA), TRAIN).worst_aclr_db == pytest.approx(best)
        running = math.inf
        for h in history:
            assert h["best_so_far"] == int(h["training_worst_aclr_db"] < running)
            running = min(running, h["training_worst_aclr_db"])


def test_nothing_is_applied_when_nothing_helps():
    loud = generate_ofdm(OFDMConfig(drive_rms=0.6))
    r = evaluate_holdout(loud, loud, PA)
    assert r["model"] is None
    assert np.array_equal(r["baseline_validation_output"], r["dpd_validation_output"])


@pytest.mark.parametrize("amplifier,least", [(PA, 20), (other_amplifier, 19)])
def test_correction_holds_on_signals_it_has_not_seen(amplifier, least):
    for seed in range(4):
        train = generate_ofdm(OFDMConfig(seed=100 + seed))
        fresh = generate_ofdm(OFDMConfig(seed=200 + seed, symbols=24))
        r = evaluate_holdout(train, fresh, amplifier, iterations=2)
        before, after = r["baseline_validation_output"], r["dpd_validation_output"]
        assert leakage(before) - leakage(after) > least
        assert r["dpd_metrics"].evm_percent < 0.1 * r["baseline_metrics"].evm_percent
        assert abs(r["dpd_drive"]).max() <= 1 + 1e-12
        assert abs(r["dpd_metrics"].output_power_db - r["baseline_metrics"].output_power_db) < 0.35


def test_capture_noise_has_the_stated_level():
    noise = capture(CHECK, 20, np.random.default_rng(1)) - CHECK
    assert np.mean(abs(CHECK)**2) / np.mean(abs(noise)**2) == pytest.approx(100, rel=0.05)


def test_robustness_table_shows_where_the_correction_stops_helping():
    rows = {r["case"]: r for r in robustness(PA, signals=2)}
    drive = [rows[f"drive {d:.2f}"]["median_improvement_db"] for d in (0.20, 0.25, 0.30, 0.35, 0.40)]
    assert drive == sorted(drive, reverse=True)
    assert drive[0] > 28 and drive[-1] < 8
    for row in rows.values():
        assert row["median_before_db"] - row["median_after_db"] == pytest.approx(row["median_improvement_db"], abs=0.01)
        assert row["smallest_improvement_db"] <= row["median_improvement_db"]
    changed = rows["amplifier changed by 5% after fitting"]["median_improvement_db"]
    assert 10 < changed < rows["drive 0.25"]["median_improvement_db"] - 4
    assert abs(am_am_am_pm(drifted(PA, 0.05), np.array([0.01]))[0][0] / am_am_am_pm(PA, np.array([0.01]))[0][0] - 0.95) < 0.001


def test_bad_inputs_are_refused():
    for change in ({"fft_size": 250}, {"drive_rms": math.nan}, {"drive_rms": 0}, {"symbols": 2}, {"cyclic_prefix": 256}):
        with pytest.raises(ValueError):
            generate_ofdm(OFDMConfig(**change))
    holed = CHECK.copy()
    holed[500] = np.nan
    with pytest.raises(ValueError, match="missing values"):
        fit_indirect_learning(CHECK, holed)
    for bad in (lambda: fit_indirect_learning(np.ones(10), np.ones(9)),
                lambda: fit_indirect_learning(CHECK, CHECK, orders=(2,)), lambda: measure(holed, CHECK),
                lambda: measure(CHECK[:100], CHECK[:100]), lambda: amplify(CHECK, replace(PA, input_limit=math.nan)),
                lambda: adapt_indirect_learning(CHECK, PA, iterations=0)):
        with pytest.raises(ValueError):
            bad()


def test_command_line(tmp_path):
    run = subprocess.run([sys.executable, "-m", "dpd", "--output", str(tmp_path), "--signals", "1", "--iterations", "1",
                          "--drive-rms", "0.45"], check=True, capture_output=True, text=True)
    assert "WARNING: the correction helps little" in run.stdout
    summary = json.loads((tmp_path / "summary.json").read_text())
    assert summary["drive_rms"] == 0.45 and summary["correction_used"]
    for name in ("spectrum.png", "aclr_comparison.png", "pa_characteristics.png", "validation_spectrum.csv",
                 "validation_iq_preview.csv"):
        assert (tmp_path / name).stat().st_size > 100
    with (tmp_path / "robustness.csv").open() as f:
        assert len(list(csv.DictReader(f))) == 11
    bad = subprocess.run([sys.executable, "-m", "dpd", "--drive-rms", "nan"], capture_output=True, text=True)
    assert bad.returncode == 2
