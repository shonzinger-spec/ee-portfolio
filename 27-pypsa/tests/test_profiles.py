"""Tests for the deterministic 24-hour profile builders and their validation."""

from __future__ import annotations

import numpy as np
import pytest

from feeder33 import config, profiles


@pytest.fixture(scope="module")
def profs():
    return profiles.build_profiles()


def test_load_shape_peak_is_one_at_hour_20():
    shape = profiles.load_shape()
    assert shape.shape == (24,)
    assert shape.max() == pytest.approx(1.0, abs=1e-15)
    assert int(np.argmax(shape)) == 20


def test_load_shape_finite_positive_range(profs):
    arr = np.asarray(profs["load"])
    assert np.all(np.isfinite(arr))
    assert np.all(arr > 0.0) and np.all(arr <= 1.0)
    # overnight trough below half of the evening peak (documented design)
    assert arr[:6].max() < 0.55 * arr[20]


def test_solar_exactly_zero_at_night_all_sites(profs):
    for bus, arr in profs["solar"].items():
        arr = np.asarray(arr)
        assert np.all(arr[: profiles.SUNRISE_H] == 0.0)
        assert np.all(arr[profiles.SUNSET_H:] == 0.0)
        assert arr.shape == (24,)


def test_solar_positive_midday_and_bounded(profs):
    for bus, arr in profs["solar"].items():
        arr = np.asarray(arr)
        assert arr[12] > 0.5                      # clear-sky-ish midday
        assert arr.max() <= 1.0 + 1e-15
        assert int(np.argmax(arr)) in (12, 13, 14)  # bell peaks early afternoon


def test_wind_floor_and_ceiling(profs):
    for bus, arr in profs["wind"].items():
        arr = np.asarray(arr)
        assert np.all(arr >= profiles.WIND_FLOOR - 1e-12)
        assert np.all(arr <= 1.0 + 1e-15)
        assert arr.shape == (24,)


def test_wind_night_peak_mixed_regime(profs):
    for bus, arr in profs["wind"].items():
        arr = np.asarray(arr)
        night = float(arr[:7].mean())             # hours 0-6
        afternoon = float(arr[10:17].mean())      # hours 10-16
        assert night > afternoon + 0.05           # documented night peak


def test_profiles_rebuild_deterministic():
    a, b = profiles.build_profiles(), profiles.build_profiles()
    assert np.array_equal(np.asarray(a["load"]), np.asarray(b["load"]))
    for bus in config.PV_UNITS:
        assert np.array_equal(np.asarray(a["solar"][bus]), np.asarray(b["solar"][bus]))
    for bus in config.WIND_UNITS:
        assert np.array_equal(np.asarray(a["wind"][bus]), np.asarray(b["wind"][bus]))


def test_seed_changes_profiles():
    s1 = profiles.solar_cf(seed=8130)
    s2 = profiles.solar_cf(seed=8132)
    assert not np.array_equal(np.asarray(s1["bus_11"]), np.asarray(s2["bus_11"]))
    w1 = profiles.wind_cf(seed=8131)
    w2 = profiles.wind_cf(seed=8133)
    assert not np.array_equal(np.asarray(w1["bus_07"]), np.asarray(w2["bus_07"]))


def test_nan_in_profile_rejected(profs):
    bad = {"load": np.asarray(profs["load"]).copy(), "solar": dict(profs["solar"]),
           "wind": dict(profs["wind"]), "snapshots": np.arange(24)}
    bad["solar"]["bus_11"] = np.asarray(bad["solar"]["bus_11"]).copy()
    bad["solar"]["bus_11"][12] = np.nan
    with pytest.raises(profiles.ProfileError):
        profiles.validate_profiles(bad)


def test_out_of_range_profiles_rejected(profs):
    base = {"load": np.asarray(profs["load"]), "solar": dict(profs["solar"]),
            "wind": dict(profs["wind"]), "snapshots": np.arange(24)}
    over = dict(base)
    over["solar"] = dict(base["solar"])
    over["solar"]["bus_14"] = np.asarray(base["solar"]["bus_14"]).copy()
    over["solar"]["bus_14"][13] = 1.5
    with pytest.raises(profiles.ProfileError):
        profiles.validate_profiles(over)
    neg = dict(base)
    neg["load"] = np.asarray(base["load"]).copy()
    neg["load"][3] = -0.1
    with pytest.raises(profiles.ProfileError):
        profiles.validate_profiles(neg)


def test_wrong_length_profile_rejected(profs):
    base = {"load": np.asarray(profs["load"]), "solar": dict(profs["solar"]),
            "wind": dict(profs["wind"]), "snapshots": np.arange(24)}
    short = dict(base)
    short["load"] = np.asarray(base["load"])[:12]
    with pytest.raises(profiles.ProfileError):
        profiles.validate_profiles(short)


def test_configured_seeds_outside_forbidden_block():
    lo, hi = config.FORBIDDEN_SEED_RANGE
    assert not (lo <= config.SEED_SOLAR <= hi)
    assert not (lo <= config.SEED_WIND <= hi)
    assert config.check_seeds() == []


def test_site_jitter_within_amplitude():
    j = profiles.site_jitter(8132, ["bus_11", "bus_14"], 0.05)
    for v in j.values():
        assert 0.95 <= v <= 1.05
