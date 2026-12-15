import numpy as np
import pytest

from mimo_precoder import Config, generate_channel, link_metrics, precoder, run


def test_channel_shape_norms_and_seed_reproducibility():
    config = Config(symbols=500)
    first = generate_channel(config)
    second = generate_channel(config)
    assert first.shape == (8, 64)
    assert np.allclose(first, second)
    assert np.allclose(np.linalg.norm(first, axis=1), 1.0)


@pytest.mark.parametrize("method", ["zf", "mmse"])
def test_precoders_have_correct_shape_and_equal_power(method):
    config = Config(symbols=500)
    channel = generate_channel(config)
    weights = precoder(channel, method, noise_var=0.02, total_power_w=1.0)
    assert weights.shape == (64, 8)
    assert np.isfinite(weights).all()
    assert np.linalg.norm(weights, ord="fro") ** 2 == pytest.approx(1.0, rel=1e-12)


def test_zf_nulls_interuser_coupling_to_numerical_tolerance():
    channel = generate_channel(Config(symbols=500))
    weights = precoder(channel, "zf", noise_var=0.01)
    effective = channel @ weights
    off_diagonal = effective - np.diag(np.diag(effective))
    assert np.max(np.abs(off_diagonal)) < 1e-12


def test_analytical_and_empirical_sinr_are_consistent():
    channel = generate_channel(Config(symbols=60000))
    weights = precoder(channel, "mmse", noise_var=0.025)
    metrics = link_metrics(channel, weights, noise_var=0.025, total_power_w=1.0,
                           symbols=60000, seed=17)
    analytical = metrics["sinr_db"]
    empirical = 10 * np.log10(metrics["empirical_sinr_linear"])
    assert np.max(np.abs(analytical - empirical)) < 0.5
    assert metrics["sum_rate_bps_hz"] > 0


def test_snr_sweep_is_finite_for_both_methods():
    config = Config(symbols=1000, snr_db=(-10, 0, 20, 40))
    result = run(config)
    assert len(result["rows"]) == 8
    assert {row["method"] for row in result["rows"]} == {"zf", "mmse"}
    assert all(np.isfinite(row["sinr_db"]).all() for row in result["rows"])
    assert all(row["tx_power_w"] == pytest.approx(1.0, rel=1e-12) for row in result["rows"])


def test_bad_configuration_and_method_fail_clearly():
    with pytest.raises(ValueError, match="one azimuth"):
        generate_channel(Config(users=7))
    with pytest.raises(ValueError, match="method"):
        precoder(np.eye(2), "matched", 0.1)
