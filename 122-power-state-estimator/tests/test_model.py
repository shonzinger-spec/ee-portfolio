import json
import math
import subprocess
import sys
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest

from psse.model import Branch, ConvergenceError, Grid, Measurement, UnobservableError, robust_estimate, wls

LINES = [Branch(0, 1, .02, .08, .03), Branch(1, 2, .03, .1, .02), Branch(2, 3, .025, .09, .05), Branch(0, 2, .04, .15), Branch(1, 3, 0, .12)]
V, TH = np.array([1.01, 1.0, .985, .98]), np.deg2rad([0, -1, -2, -3])


def grid():
    return Grid(4, LINES)


def truth(g):
    return g.pack(V, TH)


def meters(g, x, seed=None):
    rng = np.random.default_rng(seed)
    specs = [("vm", {"bus": i}, .002) for i in range(4)] + [("va", {"bus": i}, .001) for i in (1, 3)]
    specs += [(k, {"bus": i}, .01) for i in range(4) for k in ("pinj", "qinj")]
    specs += [(k, {"f": b.f, "t": b.t}, .01) for b in LINES[:3] for k in ("pflow", "qflow")]
    out = []
    for i, (kind, place, sigma) in enumerate(specs):
        m = Measurement(kind, 0.0, sigma**2, name=f"m{i}", **place)
        out.append(replace(m, value=g.predict(x, m) + (rng.normal(0, sigma) if seed is not None else 0)))
    return out


def test_flows_match_a_hand_calculation():
    g, x = grid(), truth(grid())
    phasor = V * np.exp(1j * TH)
    injected = np.zeros(4, complex)
    for b in LINES:
        for here, there in ((b.f, b.t), (b.t, b.f)):
            current = (phasor[here] - phasor[there]) / (b.r + 1j * b.x) + phasor[here] * 1j * b.b / 2
            power = phasor[here] * current.conjugate()
            injected[here] += power
            assert g.predict(x, Measurement("pflow", 0, 1, f=here, t=there)) == pytest.approx(power.real, abs=1e-12)
            assert g.predict(x, Measurement("qflow", 0, 1, f=here, t=there)) == pytest.approx(power.imag, abs=1e-12)
    for bus in range(4):
        assert g.predict(x, Measurement("pinj", 0, 1, bus=bus)) == pytest.approx(injected[bus].real, abs=1e-12)
        assert g.predict(x, Measurement("qinj", 0, 1, bus=bus)) == pytest.approx(injected[bus].imag, abs=1e-12)
        assert g.predict(x, Measurement("vm", 0, 1, bus=bus)) == V[bus] and g.predict(x, Measurement("va", 0, 1, bus=bus)) == TH[bus]


def test_slopes_match_small_changes():
    g, x = Grid(4, LINES, reference=2), None
    x = g.pack(V, TH - TH[2])
    ms = meters(g, x) + [Measurement("pflow", 0, 1, f=2, t=1), Measurement("va", 0, 1, bus=2)]
    slope = g.jacobian(x, ms)
    for j in range(7):
        step = np.zeros(7)
        step[j] = 1e-6
        change = [(g.predict(x + step, m) - g.predict(x - step, m)) / 2e-6 for m in ms]
        assert slope[:, j] == pytest.approx(change, abs=1e-7)


def test_parallel_lines_are_told_apart():
    g = Grid(2, [Branch(0, 1, .02, .08), Branch(1, 0, .05, .3)])
    x = g.pack(np.ones(2), np.array([0, -.05]))
    with pytest.raises(ValueError, match="parallel"):
        g.predict(x, Measurement("pflow", 0, 1, f=0, t=1))
    flows = [g.predict(x, Measurement("pflow", 0, 1, f=0, t=1, branch=k)) for k in (0, 1)]
    assert sum(flows) == pytest.approx(g.predict(x, Measurement("pinj", 0, 1, bus=0))) and flows[0] > 3 * flows[1]
    with pytest.raises(ValueError, match="no such line"):
        grid().predict(truth(grid()), Measurement("pflow", 0, 1, f=0, t=3))


def test_perfect_readings_give_the_exact_state():
    for reference in (0, 3):
        g = Grid(4, LINES, reference)
        x = g.pack(V, TH - TH[reference])
        r = wls(g, meters(g, x))
        assert r.voltage == pytest.approx(V, abs=1e-9) and r.angle_rad == pytest.approx(TH - TH[reference], abs=1e-9)
        assert r.iterations < 8 and not r.unchecked


def test_result_is_the_weighted_minimum():
    g = grid()
    ms = meters(g, truth(g), 5)
    r = wls(g, ms)
    x = g.pack(r.voltage, r.angle_rad)
    cost = lambda y: sum((m.value - g.predict(y, m))**2 / m.variance for m in ms)
    for j in range(7):
        for d in (-1e-4, 1e-4):
            step = np.zeros(7)
            step[j] = d
            assert cost(x + step) > cost(x)


def test_stated_errors_match_repeated_measurements():
    g, x = grid(), truth(grid())
    errors, fits = [], []
    for seed in range(600):
        r = wls(g, meters(g, x, seed))
        errors.append(g.pack(r.voltage, r.angle_rad) - x)
        fits.append(r.normalized_residual)
    assert np.std(errors, axis=0) == pytest.approx(np.sqrt(np.diag(r.covariance)), rel=.1)
    assert np.sqrt(np.mean(np.square(fits), axis=0)) == pytest.approx(np.ones(len(fits[0])), abs=.1)


def test_each_bad_reading_is_found():
    g, x = grid(), truth(grid())
    for i, m in enumerate(meters(g, x, 1)):
        ms = meters(g, x, 1)
        ms[i] = replace(m, value=m.value + 30 * math.sqrt(m.variance))
        r = robust_estimate(g, ms)
        assert r.rejected == [m.name] and not r.suspects and len(r.measurements) == len(ms) - 1
        assert r.voltage == pytest.approx(V, abs=.008)
    assert robust_estimate(g, meters(g, x, 1)).rejected == []


def test_limits_of_rejection():
    g, x = grid(), truth(grid())
    ms = meters(g, x)
    for i in (6, 9, 14):
        ms[i] = replace(ms[i], value=ms[i].value + .5)
    full = robust_estimate(g, ms)
    assert sorted(full.rejected) == ["m14", "m6", "m9"] and not full.suspects
    short = robust_estimate(g, ms, max_rejections=2)
    assert len(short.rejected) == 2 and short.suspects and np.max(short.normalized_residual) > 3
    none = robust_estimate(g, ms, max_rejections=0)
    assert none.rejected == [] and len(none.suspects) > 1
    ms = meters(g, x)
    ms[0] = replace(ms[0], value=ms[0].value + .0085)  # fits 4 times worse than its error
    worst = np.max(wls(g, ms).normalized_residual)
    assert robust_estimate(g, ms, threshold=worst * 1.01).rejected == []
    assert robust_estimate(g, ms, threshold=worst * .99).rejected == ["m0"]


def simple(extra):
    """Two buses: one voltage, one angle and the reactive flow are just enough."""
    g = Grid(2, [Branch(0, 1, .02, .1)])
    x = g.pack(np.array([1.0, .97]), np.array([0, -.04]))
    spec = [("vm", {"bus": 0}), ("va", {"bus": 1}), ("qflow", {"f": 0, "t": 1})] + extra
    ms = [Measurement(k, 0, 1e-4, name=f"{k}{i}", **p) for i, (k, p) in enumerate(spec)]
    return g, x, [replace(m, value=g.predict(x, m)) for m in ms]


def test_readings_that_nothing_confirms_are_named():
    g, x, ms = simple([])
    ms[2] = replace(ms[2], value=ms[2].value + .2)  # wrong, and nothing can show it
    r = robust_estimate(g, ms)
    assert r.unchecked == ["vm0", "va1", "qflow2"] and not r.rejected and not r.suspects
    assert np.all(r.normalized_residual == 0) and abs(r.voltage[1] - .97) > .01


def test_two_readings_that_only_confirm_each_other_are_not_settled():
    g, x, ms = simple([("vm", {"bus": 0})])
    ms[3] = replace(ms[3], value=1.2)
    r = robust_estimate(g, ms)
    assert r.rejected == [] and r.suspects == ["vm0", "vm3"] and r.unchecked == ["va1", "qflow2"]


def test_too_few_readings_are_refused():
    g, x = grid(), truth(grid())
    with pytest.raises(UnobservableError, match="fewer"):
        wls(g, [Measurement("vm", 1.0, .01, bus=i) for i in range(4)])
    full = meters(g, x)
    with pytest.raises(UnobservableError, match="determine"):
        wls(g, [Measurement("vm", 1.0, .01, bus=i) for i in range(4)] * 3)
    lossless = Grid(4, [replace(b, r=0) for b in LINES])  # here reactive power says nothing about the sign of an angle
    with pytest.raises(UnobservableError, match="determine"):
        wls(lossless, [m for m in meters(lossless, x) if m.kind in ("vm", "qinj", "qflow")])
    loose = [replace(m, variance=m.variance * 1e6) for m in full]
    with pytest.raises(UnobservableError, match="barely"):
        wls(g, loose)


def test_no_answer_is_reported():
    g, x = grid(), truth(grid())
    with pytest.raises(ConvergenceError, match="after 1 steps"):
        wls(g, meters(g, x), max_iter=1)
    assert wls(g, meters(g, x), initial=x, max_iter=1).iterations == 1


def test_wildly_wrong_readings_still_give_an_answer():
    g, x = grid(), truth(grid())
    for i in range(20):
        for size in (-4, 4):
            ms = meters(g, x)
            ms[i] = replace(ms[i], value=ms[i].value + size)
            try:
                wls(g, ms)
            except ConvergenceError:
                assert ms[i].kind == "vm"  # a magnitude of -3 or 5 has no sensible fit
    ms = meters(g, x)
    ms[18], ms[4] = replace(ms[18], value=ms[18].value - 2), replace(ms[4], value=ms[4].value - 4)
    wls(g, ms)  # full steps would jump back and forth here for ever


def test_angles_are_compared_around_the_circle():
    g = Grid(2, [Branch(0, 1, .02, .1)])
    ms = [Measurement("vm", 1.0, 1e-4, bus=0), Measurement("vm", 1.0, 1e-4, bus=1), Measurement("va", -.05 + 2 * math.pi, 1e-4, bus=1)]
    assert wls(g, ms).angle_rad[1] == pytest.approx(-.05)


def test_bad_input_is_refused():
    g, x = grid(), truth(grid())
    ms = meters(g, x)
    for change, message in (({"variance": 0.0}, "variance"), ({"variance": math.nan}, "variance"), ({"value": math.nan}, "missing"),
                            ({"bus": 4}, "no such bus"), ({"bus": -1}, "no such bus"), ({"bus": None}, "no such bus"), ({"kind": "amps"}, "unknown")):
        with pytest.raises(ValueError, match=message):
            wls(g, [replace(ms[0], **change)] + ms[1:])
    with pytest.raises(ValueError, match="no measurements"):
        wls(g, [])
    for branch in (Branch(0, 0, .1, .1), Branch(0, 5, .1, .1), Branch(0, 1, -.1, .1), Branch(0, 1, .1, 0), Branch(0, 1, math.nan, .1), Branch(0, 1, .1, .1, -1)):
        with pytest.raises(ValueError, match="branch"):
            Grid(4, LINES + [branch])
    with pytest.raises(ValueError, match="disconnected"):
        Grid(3, [Branch(0, 1, .1, .1)])
    with pytest.raises(ValueError, match="threshold"):
        robust_estimate(g, ms, threshold=0)


def test_command_line(tmp_path):
    command = [sys.executable, "-m", "psse", "--output", str(tmp_path / "out")]
    subprocess.run(command, check=True, capture_output=True)
    summary = json.loads((tmp_path / "out/summary.json").read_text())
    assert summary["rejected_measurements"] == ["scada_pinj_3"] and summary["unsettled_suspects"] == [] and summary["used_measurements"] == 16
    assert summary["max_abs_voltage_error_pu"] < 3 * summary["largest_expected_voltage_error_pu"]
    assert len((tmp_path / "out/residuals.csv").read_text().splitlines()) == 17
    assert (tmp_path / "out/estimate.png").read_bytes().startswith(b"\x89PNG")
    cfg = json.loads((Path(__file__).resolve().parent.parent / "examples/grid.json").read_text())
    cfg["bad_data"]["name"] = "typo"
    (tmp_path / "bad.json").write_text(json.dumps(cfg))
    r = subprocess.run([*command, "--input", str(tmp_path / "bad.json")], capture_output=True, text=True)
    assert r.returncode == 2 and "unknown measurement" in r.stderr and "Traceback" not in r.stderr
