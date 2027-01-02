import csv
import json
import math
import subprocess
import sys
from dataclasses import fields, replace
from pathlib import Path

import numpy as np
import pytest

from pdn.model import Capacitor, Network, analyze, branches, impedance, load_network, summary, total

ROOT = Path(__file__).resolve().parents[1]
NAME, BOARD = load_network(ROOT / "examples/board.json")


def test_series_path_by_hand():
    z = impedance(np.array([1e6]), .02, 1e-9, 1e-6)[0]
    assert z == pytest.approx(.02 + 1j * (2 * math.pi * 1e-3 - 1 / (2 * math.pi)))
    assert impedance(np.array([1 / (2 * math.pi * math.sqrt(1e-15))]), .02, 1e-9, 1e-6)[0] == pytest.approx(.02, abs=1e-12)
    assert impedance(np.array([1e6]), .003, 15e-9)[0] == pytest.approx(.003 + 2j * math.pi * .015)


def test_all_paths_are_in_parallel():
    w = 2 * math.pi * 7e6
    y = 0
    for c in BOARD.capacitors:
        y += c.count / (c.esr_ohm + 1j * w * (c.esl_h + c.mount_loop_h) + 1 / (1j * w * c.capacitance_f))
    y += 1 / (.002 + 1j * w * .12e-9 + 1 / (1j * w * 3.3e-9)) + 1 / (.003 + 1j * w * 15e-9)
    assert total(BOARD, np.array([7e6]))[0] == pytest.approx(1 / y)
    assert list(branches(BOARD, np.array([1e6]))) == ["bulk_22uF", "mid_1uF", "hf_100nF", "hf_10nF", "plane", "regulator"]
    assert "regulator" not in branches(replace(BOARD, regulator_ohm=None), np.array([1e6]))


def test_two_lossy_paths_peak_where_theory_says():
    """An inductor-like and a capacitor-like path with the same resistance R = sqrt(L / C) / 10."""
    low, high = Capacitor("big", 1.0, .01, 1e-9), Capacitor("small", 1e-7, .01, 0.0)
    n = Network((low, high), 1e-3, 0, 1e-15, f_min_hz=1e6, f_max_hz=1e8, target_impedance_ohm=.2)
    peaks = analyze(n)["peaks"]
    f = np.linspace(1.5e7, 1.7e7, 400001)
    z = np.abs(1 / (1 / impedance(f, .01, 1e-9, 1.0) + 1 / impedance(f, .01, 0, 1e-7)))
    assert len(peaks) == 1 and peaks[0]["frequency_hz"] == pytest.approx(f[z.argmax()], rel=1e-5) and peaks[0]["impedance_ohm"] == pytest.approx(z.max(), rel=1e-6)
    assert z.max() == pytest.approx((1e-9 / 1e-7) / .02, rel=.02)
    assert (peaks[0]["inductive_side"], peaks[0]["capacitive_side"], peaks[0]["over_target"]) == ("big", "small", True)


@pytest.mark.parametrize("points", [50, 100, 200, 1000, 3000])
def test_peaks_do_not_depend_on_the_step(points):
    peaks = analyze(replace(BOARD, points_per_decade=points))["peaks"]
    assert [p["frequency_hz"] / 1e6 for p in peaks] == pytest.approx([.26580, 2.4897, 13.2316, 65.357, 208.965], rel=1e-4)
    assert [p["impedance_ohm"] for p in peaks] == pytest.approx([.039560, .025106, .037628, .058219, .94405], rel=1e-3)
    assert [p["over_target"] for p in peaks] == [False, False, False, True, True]
    assert [(p["inductive_side"], p["capacitive_side"]) for p in peaks[:4]] == [("regulator", "bulk_22uF"), ("bulk_22uF", "mid_1uF"), ("mid_1uF", "hf_100nF"), ("hf_100nF", "hf_10nF")]


def test_prominence_is_measured_from_the_higher_valley():
    dense = np.geomspace(1e3, 1e9, 600001)
    db = 20 * np.log10(np.abs(total(BOARD, dense)))
    p = analyze(BOARD)["peaks"][1]
    i = np.searchsorted(dense, p["frequency_hz"])
    left = db[np.searchsorted(dense, analyze(BOARD)["peaks"][0]["frequency_hz"]):i].min()
    assert p["prominence_db"] == pytest.approx(db[i] - left, abs=.02)
    assert len(analyze(replace(BOARD, peak_prominence_db=p["prominence_db"] + .1))["peaks"]) == 4


def test_ranges_over_the_target():
    r = analyze(BOARD)
    bands = r["bands_over_target"]
    assert len(bands) == 3 and bands[-1]["to_hz"] == pytest.approx(1e9)
    for band in bands:
        edges = [band["from_hz"]] + ([band["to_hz"]] if band is not bands[-1] else [])
        assert np.abs(total(BOARD, np.array(edges))) == pytest.approx(.05, rel=1e-6)
    assert bands[1]["worst_ohm"] == pytest.approx(r["peaks"][4]["impedance_ohm"]) and bands[1]["worst_at_hz"] == pytest.approx(r["peaks"][4]["frequency_hz"])
    tight = replace(BOARD, target_impedance_ohm=.0582, points_per_decade=50)  # only the very top of one peak is above it
    assert any(60e6 < b["from_hz"] < b["to_hz"] < 70e6 for b in analyze(tight)["bands_over_target"])
    low = analyze(replace(BOARD, regulator_ohm=None))["bands_over_target"][0]
    assert low["from_hz"] == pytest.approx(1e3) and low["worst_ohm"] > 6
    easy = replace(BOARD, target_impedance_ohm=2.0)
    assert summary("x", easy, analyze(easy))["target_met"] is True and summary(NAME, BOARD, r)["target_met"] is False
    none = replace(BOARD, target_impedance_ohm=None)
    assert summary("x", none, analyze(none))["target_met"] is None and analyze(none)["peaks"][0]["over_target"] is None


def test_bad_values_are_refused():
    good = BOARD.capacitors[0]
    for item in ("capacitance_f", "esr_ohm", "esl_h", "mount_loop_h"):
        for bad in (math.nan, -1e-9):
            with pytest.raises(ValueError, match=item):
                replace(good, **{item: bad})
    for bad in (0, 2.5, True):
        with pytest.raises(ValueError, match="count"):
            replace(good, count=bad)
    with pytest.raises(ValueError, match="non-empty"):
        replace(good, name="")
    for item in fields(Network)[1:]:
        with pytest.raises(ValueError, match=item.name):
            replace(BOARD, **{item.name: math.nan})
    for capacitors in ((good, good), (replace(good, name="plane"),)):
        with pytest.raises(ValueError, match="unique"):
            replace(BOARD, capacitors=capacitors)
    for change, message in (({"capacitors": ()}, "at least one"), ({"f_max_hz": 1.1e9}, "1 GHz"), ({"f_max_hz": 500.0}, "f_min"), ({"points_per_decade": 20}, "50"),
                            ({"target_impedance_ohm": 0.0}, "target")):
        with pytest.raises(ValueError, match=message):
            replace(BOARD, **change)


def test_command_line(tmp_path):
    out = tmp_path / "out"
    own = json.loads((ROOT / "examples/board.json").read_text())
    own["capacitors"] = own["capacitors"][:2]
    (tmp_path / "own.json").write_text(json.dumps(own))
    command = [sys.executable, "-m", "pdn", "--out", str(out)]
    subprocess.run([*command, "--network", str(tmp_path / "own.json")], check=True, capture_output=True)
    assert len(json.loads((out / "summary.json").read_text())["network"]["capacitors"]) == 2
    subprocess.run(command, check=True, capture_output=True)
    assert len(json.loads((out / "summary.json").read_text())["peaks"]) == 5
    with (out / "impedance.csv").open() as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == 1201 and float(rows[0]["impedance_ohm"]) == pytest.approx(.003, rel=.01) and "branch_regulator_ohm" in rows[0]
    assert (out / "impedance.png").read_bytes().startswith(b"\x89PNG")
    own["capacitorz"] = 1
    (tmp_path / "own.json").write_text(json.dumps(own))
    r = subprocess.run([*command, "--network", str(tmp_path / "own.json")], capture_output=True, text=True)
    assert r.returncode == 2 and "Traceback" not in r.stderr
