import json
import subprocess
import sys

import numpy as np
import pytest

from dpd.linearizer import fit_indirect_learning
from dpd.metrics import measure
from dpd.pa import MemoryPolynomialPA, am_am_am_pm, default_pa, memory_polynomial
from dpd.pipeline import adapt_indirect_learning, evaluate_holdout
from dpd.signal import OFDMConfig, generate_ofdm


def test_ofdm_waveform_has_requested_rms_and_seeded_reproducibility():
    cfg = OFDMConfig(seed=88026)
    x = generate_ofdm(cfg)
    assert np.sqrt(np.mean(np.abs(x)**2)) == pytest.approx(cfg.drive_rms)
    assert np.array_equal(x, generate_ofdm(cfg))
    assert not np.array_equal(x, generate_ofdm(OFDMConfig(seed=cfg.seed+1)))


def test_default_pa_exhibits_am_am_compression_and_am_pm_rotation():
    pa = default_pa()
    out, phase = am_am_am_pm(pa, np.array([0.1, 0.8]))
    assert out[1] / 0.8 < out[0] / 0.1
    assert phase[1] != pytest.approx(phase[0])


def test_memory_polynomial_is_finite_and_includes_delayed_terms():
    x = np.zeros(16, dtype=complex)
    x[0] = 1
    pa = MemoryPolynomialPA((1,), ((1+0j, 0.25+0j),))
    y = memory_polynomial(x, pa)
    assert y[0] == pytest.approx(1)
    assert y[1] == pytest.approx(0.25)
    assert np.all(np.isfinite(y))


def test_least_squares_postdistorter_reduces_training_reconstruction_error():
    x = generate_ofdm(OFDMConfig(seed=1, symbols=12, drive_rms=0.35))
    pa = default_pa()
    y = memory_polynomial(x, pa)
    model = fit_indirect_learning(x, y)
    from dpd.linearizer import apply_dpd
    estimated = apply_dpd(y, model)
    start = model.memory_depth + 8
    assert np.sqrt(np.mean(np.abs(estimated[start:] - x[start:])**2)) < np.sqrt(np.mean(np.abs(y[start:] - x[start:])**2))


def test_adaptation_accepts_only_training_aclr_improvements():
    train = generate_ofdm(OFDMConfig(seed=88026, symbols=32))
    model, history = adapt_indirect_learning(train, default_pa(), iterations=4)
    assert history[1]["accepted"] == 1
    assert history[1]["training_worst_aclr_db"] < history[0]["training_worst_aclr_db"]
    assert history[-1]["accepted"] == 0
    assert model.memory_depth == 3


def test_dpd_improves_held_out_aclr_and_evm_with_reported_papr_tradeoff():
    train = generate_ofdm(OFDMConfig(seed=88026, symbols=32))
    validation = generate_ofdm(OFDMConfig(seed=88027, symbols=16))
    result = evaluate_holdout(train, validation, default_pa())
    before = result["baseline_metrics"]
    after = result["dpd_metrics"]
    assert before.worst_aclr_db - after.worst_aclr_db >= 5.0
    assert after.evm_percent < before.evm_percent
    assert after.papr_db > before.papr_db


def test_metrics_show_near_zero_evm_for_passthrough():
    x = generate_ofdm(OFDMConfig(symbols=4))
    report = measure(x, x)
    assert report.evm_percent < 1e-10
    assert report.worst_aclr_db < -250


def test_invalid_waveform_and_fit_shapes_are_rejected():
    with pytest.raises(ValueError):
        generate_ofdm(OFDMConfig(fft_size=250))
    with pytest.raises(ValueError):
        fit_indirect_learning(np.ones(10), np.ones(9))


def test_cli_writes_holdout_metrics_spectra_and_plots(tmp_path):
    subprocess.run([sys.executable, "-m", "dpd", "--output", str(tmp_path)], check=True)
    summary = json.loads((tmp_path / "summary.json").read_text())
    assert summary["dpd_validation"]["worst_aclr_db"] < summary["baseline_validation"]["worst_aclr_db"] - 5
    for filename in ("spectrum.png", "aclr_comparison.png", "pa_characteristics.png",
                     "validation_spectrum.csv", "validation_iq_preview.csv", "adaptation_history.csv"):
        assert (tmp_path / filename).is_file()
        assert (tmp_path / filename).stat().st_size > 100
