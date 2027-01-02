import csv
import json
import math
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

from reflection.io import read_csv, read_wrdata
from reflection.model import Waveform, analyze, arrival, one_period, port_waves

ROOT = Path(__file__).resolve().parents[1]
T = 2e-9


def signal(load, harmonics=((1, .5), (3, .2), (5, .1)), z0=50.0, n=2001, periods=3, offset=0.0, period=T):
    """A record built from waves with known reflection: load(omega) is the impedance at each frequency."""
    t = np.linspace(0, periods * period, n)
    v, i = np.full(n, offset), np.full(n, offset / load(0).real)
    for k, size in harmonics:
        w = 2 * math.pi * k / period
        g = (load(w) - z0) / (load(w) + z0)
        wave = size * np.exp(1j * (w * t + .3 * k))
        v, i = v + (wave * (1 + g)).real, i + (wave * (1 - g)).real / z0
    return Waveform(t, v, i)


def parallel(r, c):
    return lambda w: r / (1 + 1j * w * r * c)


def test_waves_by_hand():
    w = Waveform(np.arange(16.0), np.full(16, 4.0), np.full(16, .03))
    a, b = port_waves(w, 100.0)
    assert a == pytest.approx(3.5) and b == pytest.approx(.5) and a + b == pytest.approx(4)


@pytest.mark.parametrize("load", [parallel(50, 2e-12), parallel(75, 1e-12), lambda w: 20 + 1j * w * 3e-9, lambda w: complex(100)])
@pytest.mark.parametrize("z0", [50.0, 75.0])
def test_known_loads(load, z0):
    r = analyze(signal(load, z0=z0, offset=.4), T, z0)
    w = 2 * math.pi * np.array([1, 3, 5]) / T
    want = np.array([load(x) for x in w])
    gamma = (want - z0) / (want + z0)
    assert r["frequency_hz"] == pytest.approx([.5e9, 1.5e9, 2.5e9]) and r["incident_amplitude_v"] == pytest.approx([.5, .2, .1], rel=1e-3)
    assert r["gamma"] == pytest.approx(gamma, abs=1e-4) and r["load_ohm"] == pytest.approx(want, rel=2e-3, abs=.05)
    assert r["vswr"] == pytest.approx((1 + abs(gamma)) / (1 - abs(gamma)), rel=5e-3)
    power = np.array([.5, .2, .1]) ** 2
    assert r["returned_power_share"] == pytest.approx(np.sum(power * abs(gamma) ** 2) / power.sum(), rel=2e-3)


def test_result_does_not_depend_on_uneven_samples_or_on_the_start():
    w = signal(parallel(50, 2e-12), n=6001)
    keep = np.sort(np.random.default_rng(160).choice(np.arange(1, 6000), 2500, replace=False))
    keep = np.r_[0, keep, 6000]
    uneven = Waveform(w.time_s[keep] + 5e-9, w.voltage_v[keep], w.current_a[keep])
    late = Waveform(w.time_s[1500:], w.voltage_v[1500:], w.current_a[1500:])
    for other in (uneven, late):
        assert analyze(other, T)["gamma"] == pytest.approx(analyze(w, T)["gamma"], abs=1e-3)


def test_matched_open_and_short():
    matched = analyze(signal(lambda w: complex(50)), T)
    assert matched["vswr"] == pytest.approx(1, abs=1e-4) and matched["first_over_limit_hz"] is None and matched["last_within_limit_hz"] == pytest.approx(2.5e9)
    for resistance, sign in ((1e9, 1), (1e-9, -1)):
        r = analyze(signal(lambda w: complex(resistance)), T)
        assert r["gamma"] == pytest.approx(sign, abs=1e-5) and r["vswr"].min() > 1e4 and r["first_over_limit_hz"] == pytest.approx(.5e9) and r["last_within_limit_hz"] is None
        assert not r["more_back_than_sent"]


def test_limit_between_two_frequencies():
    # |gamma| = 1/3 is VSWR 2; for 50 ohm and 2 pF that happens at 1.125 GHz.
    r = analyze(signal(parallel(50, 2e-12)), T)
    assert r["last_within_limit_hz"] == pytest.approx(.5e9) and r["first_over_limit_hz"] == pytest.approx(1.5e9) and list(r["over_limit"]) == [False, True, True]
    assert analyze(signal(parallel(50, 2e-12)), T, vswr_limit=3.0)["first_over_limit_hz"] == pytest.approx(2.5e9)


def test_weak_frequencies_are_left_out():
    w = signal(parallel(50, 2e-12), ((1, .5), (2, .003), (3, .02)))
    assert analyze(w, T)["frequency_hz"] == pytest.approx([.5e9, 1.5e9]) and len(analyze(w, T, min_incident=.005)["gamma"]) == 3


def test_reversed_current_is_noticed():
    w = signal(parallel(50, 2e-12))
    assert not analyze(w, T)["more_back_than_sent"] and analyze(Waveform(w.time_s, w.voltage_v, -w.current_a), T)["more_back_than_sent"]


def test_record_that_has_not_settled_is_refused():
    w = signal(parallel(50, 2e-12))
    fading = Waveform(w.time_s, w.voltage_v * np.exp(-w.time_s / 4e-9), w.current_a * np.exp(-w.time_s / 4e-9))
    with pytest.raises(ValueError, match="last two periods"):
        analyze(fading, T)
    with pytest.raises(ValueError, match="last two periods"):
        analyze(w, 1.7e-9)
    returning = Waveform(w.time_s, w.voltage_v + np.where(w.time_s > 4e-9, .1, 0), w.current_a - np.where(w.time_s > 4e-9, .002, 0))
    with pytest.raises(ValueError, match="last two periods"):  # only the wave coming back has changed
        analyze(returning, T)


def test_one_period_and_arrival():
    t = np.linspace(0, 10, 101)
    assert one_period(t, t, 9.0, 4.0, 4) == pytest.approx([5, 6, 7, 8])
    wave = np.where(t < 3, 1.0, np.where(t < 5, 1.04, 2.0))
    assert arrival(t, wave) == pytest.approx(5) and arrival(t, -wave) == pytest.approx(5)


def test_simulated_circuit_against_theory():
    r = analyze(read_wrdata(ROOT / "output/capacitive_breakout.wrdata"), T)
    low = r["frequency_hz"] < 10e9
    w = 2 * math.pi * r["frequency_hz"][low]
    x = 1j * w * 2e-12 * 50
    assert low.sum() >= 10 and r["gamma"][low] == pytest.approx(-x / (2 + x), abs=.005)
    assert np.imag(1 / r["load_ohm"][low]) / w == pytest.approx(2e-12, rel=.01)
    assert r["arrival_s"] == pytest.approx(1e-9, abs=5e-12)
    # A sharp step meets an empty capacitor first, which looks like a short: the largest echo is just below the full step.
    assert .7 < r["largest_reflected_share"] < 1


def test_bad_input_is_refused(tmp_path):
    t = np.arange(20.0)
    for bad in ((t[::-1], t, t), (t, t[:-1], t), (t, np.where(t == 3, np.nan, t), t), (t, t, np.where(t == 3, np.inf, t)), (t[:10], t[:10], t[:10])):
        with pytest.raises(ValueError):
            Waveform(*bad)
    w = signal(parallel(50, 2e-12))
    for name in ("period_s", "z0_ohm", "min_incident", "settled"):
        for bad in (0, -1.0, math.nan):
            with pytest.raises(ValueError, match=name):
                analyze(w, **{"period_s": T, name: bad})
    for change, text in (({"vswr_limit": 1.0}, "vswr_limit"), ({"period_s": 3.1e-9}, "at least two periods")):
        with pytest.raises(ValueError, match=text):
            analyze(w, **{"period_s": T, **change})
    with pytest.raises(ValueError, match="no changing"):
        analyze(Waveform(w.time_s, w.time_s * 0 + 1, w.time_s * 0), T)
    with pytest.raises(ValueError, match="too few"):
        analyze(Waveform(t, np.sin(t), t * 0), 5.0)
    (tmp_path / "a.csv").write_text("time_s,voltage_v\n0,1\n")
    (tmp_path / "b").write_text("t v\n" + "1 2\n" * 20)
    with pytest.raises(ValueError, match="columns"):
        read_csv(tmp_path / "a.csv")
    with pytest.raises(ValueError, match="three columns"):
        read_wrdata(tmp_path / "b")


def test_command_line(tmp_path):
    w = signal(parallel(50, 2e-12))
    with (tmp_path / "w.csv").open("w", newline="") as f:
        csv.writer(f).writerows([["time_s", "voltage_v", "current_a"], *zip(w.time_s, w.voltage_v, w.current_a)])
    command = [sys.executable, "-m", "reflection", "--input", str(tmp_path / "w.csv"), "--out", str(tmp_path), "--period"]
    subprocess.run([*command, "2e-9"], check=True, capture_output=True, cwd=ROOT)
    s, r = json.loads((tmp_path / "summary.json").read_text()), analyze(w, T)
    assert s["first_frequency_over_limit_hz"] == pytest.approx(1.5e9) and s["warning"] is None and s["share_of_changing_power_returned"] == pytest.approx(r["returned_power_share"])
    with (tmp_path / "frequencies.csv").open() as f:
        rows = list(csv.DictReader(f))
    assert [float(x["gamma_magnitude"]) for x in rows] == pytest.approx(abs(r["gamma"]), rel=1e-5) and [x["over_limit"] for x in rows] == ["0", "1", "1"]
    with (tmp_path / "reflection_analysis.csv").open() as f:
        first = next(csv.DictReader(f))
    assert float(first["incident_v"]) == pytest.approx(r["incident_v"][0]) and float(first["reflected_v"]) == pytest.approx(r["reflected_v"][0])
    assert (tmp_path / "reflection.png").read_bytes().startswith(b"\x89PNG")
    bad = subprocess.run([*command, "1.7e-9"], capture_output=True, text=True, cwd=ROOT)
    assert bad.returncode == 2 and "last two periods" in bad.stderr and "Traceback" not in bad.stderr
