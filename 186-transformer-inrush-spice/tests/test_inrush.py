from __future__ import annotations

import dataclasses
import math
import shutil
from pathlib import Path

import numpy as np
import pytest

from inrush import (
    Transformer,
    core_current_a,
    format_summary_table,
    read_trace,
    render_netlist,
    residual_flux_vector,
    run_case,
    run_sweep,
    validate,
)

NGSPICE = shutil.which("ngspice") or ("/Users/shonzinger/.local/bin/ngspice" if Path("/Users/shonzinger/.local/bin/ngspice").exists() else None)
needs_ngspice = pytest.mark.skipif(NGSPICE is None, reason="Ngspice is not installed")
CFG = Transformer()
V_PEAK = CFG.primary_line_v * math.sqrt(2.0)
RATED_PEAK_A = CFG.winding_rated_current_a * math.sqrt(2.0)


@pytest.fixture(scope="module")
def cases(tmp_path_factory: pytest.TempPathFactory) -> dict[str, tuple[list[dict], dict]]:
    """One simulation per scenario at the worst closing angle (30 deg), run once and shared."""
    root = tmp_path_factory.mktemp("ngspice")
    out = {}
    out["nominal"] = run_case(CFG, 30, root / "nominal", NGSPICE)
    out["res0"] = run_case(CFG, 30, root / "res0", NGSPICE, residual_flux_pu=0.0)
    out["res04"] = run_case(CFG, 30, root / "res04", NGSPICE, residual_flux_pu=0.4)
    out["weak_source"] = run_case(dataclasses.replace(CFG, source_l_h=2 * CFG.source_l_h), 30, root / "weak", NGSPICE)
    out["strong_sat"] = run_case(dataclasses.replace(CFG, magnetizing_l_sat_h=0.075), 30, root / "sat", NGSPICE)
    return out


def test_validation_rejects_invalid_parameters() -> None:
    with pytest.raises(ValueError, match="rating_mva"):
        validate(Transformer(rating_mva=0))
    with pytest.raises(ValueError, match="residual_flux"):
        validate(Transformer(residual_flux_pu=1.1))
    with pytest.raises(ValueError, match="taps_per_phase"):
        validate(Transformer(taps_per_phase=0))
    with pytest.raises(ValueError, match="closing_time_s"):
        validate(Transformer(closing_time_s=0.01))  # fewer than two settled cycles before closing


def test_defaults_match_per_unit_reasoning() -> None:
    zbase = CFG.primary_line_v**2 / (CFG.rating_mva * 1e6 / 3.0)
    lbase = zbase / (2 * math.pi * CFG.frequency_hz)
    assert zbase == pytest.approx(228.5, abs=0.1)
    assert CFG.magnetizing_l_sat_h / lbase == pytest.approx(0.25, abs=0.01)
    assert CFG.leakage_l_h / lbase == pytest.approx(0.0575, abs=0.002)
    assert CFG.source_l_h / lbase == pytest.approx(0.01, abs=0.002)
    assert CFG.feeder_r_ohm_per_tap / zbase == pytest.approx(0.02, abs=0.005)


def test_core_curve_is_odd_monotone_with_knee() -> None:
    base = CFG.primary_flux_base_vs
    assert core_current_a(CFG, 0.0) == 0.0
    grid = np.linspace(-3 * base, 3 * base, 601)
    values = np.array([core_current_a(CFG, x) for x in grid])
    assert np.all(np.diff(values) > 0)
    assert core_current_a(CFG, -1.7 * base) == pytest.approx(-core_current_a(CFG, 1.7 * base))
    small = 0.01 * base
    ratio = core_current_a(CFG, small) * CFG.magnetizing_l_unsat_h / small
    assert 1.0 < ratio < 1.5  # knee rounding adds a little slope below the knee
    hi, lo = 2.5 * base, 2.4 * base
    slope_sat = (core_current_a(CFG, hi) - core_current_a(CFG, lo)) / (hi - lo)
    assert slope_sat == pytest.approx(1 / CFG.magnetizing_l_sat_h, rel=0.01)


def test_residual_flux_signs_follow_closing_phase_alignment() -> None:
    zero = residual_flux_vector(CFG, 30, residual_flux_pu=0)
    aligned = residual_flux_vector(CFG, 30)
    assert zero == (0.0, 0.0, 0.0)
    assert all(abs(value) == pytest.approx(CFG.residual_flux_pu * CFG.primary_flux_base_vs) for value in aligned)
    assert aligned[0] > 0 and aligned[1] > 0 and aligned[2] < 0


def test_netlist_topology_taps_in_parallel_on_line_and_breaker_upstream(tmp_path: Path) -> None:
    text = render_netlist(CFG, 30, tmp_path / "trace.dat")
    lines = {ln.split()[0]: ln.split() for ln in text.splitlines() if ln and ln[0] not in "*.+"}
    # Source impedance feeds the line node; the breaker connects the transformer to that same node.
    assert lines["LsourceA"][2] == "line_A"
    assert lines["ScloseA"][1] == "line_A"
    # Tap loads are shunt resistors to ground at tap buses on serial feeder segments, all present before closing.
    assert lines["Rfeed1_A"][1] == "line_A"
    for tap in range(1, CFG.taps_per_phase + 1):
        assert lines[f"Rtap{tap}_A"][1] == f"tap{tap}_A" and lines[f"Rtap{tap}_A"][2] == "0"
    # Taps do not pass through the (open) breaker.
    assert "sw_A" not in " ".join(lines[f"Rtap{tap}_A"][1] for tap in range(1, 4))


def test_trace_parser_rejects_nonmonotonic_time(tmp_path: Path) -> None:
    trace = tmp_path / "bad.dat"
    trace.write_text("time i\n0 1\n0 2\n", encoding="utf-8")
    with pytest.raises(ValueError, match="non-finite values or non-increasing time"):
        read_trace(trace)


@needs_ngspice
def test_pre_close_current_is_zero_and_voltages_stay_physical(cases) -> None:
    for name, (_, s) in cases.items():
        assert s["pre_close_peak_current_a"] < 1e-3 * RATED_PEAK_A, name  # < 0.1 % of rated peak through the open breaker
        assert s["max_tap_peak_v"] < 1.5 * V_PEAK, name
        assert s["max_core_node_peak_v"] < 1.5 * V_PEAK, name
    # Taps are live before closing, below source voltage by feeder/load regulation only.
    s = cases["nominal"][1]
    assert 0.95 * CFG.primary_line_v < s["pre_close_tap_rms_v_min"] <= s["pre_close_tap_rms_v_max"] < CFG.primary_line_v


@needs_ngspice
def test_steady_load_current_matches_analytic_load(cases) -> None:
    s = cases["nominal"][1]
    expected_peak = math.sqrt(2.0) * CFG.primary_line_v / CFG.load_resistance_ohm
    assert s["last_cycle_peak_current_a"] == pytest.approx(expected_peak, rel=0.05)


@needs_ngspice
def test_inrush_exceeds_steady_load_and_scales_with_residual_flux(cases) -> None:
    peak = {k: cases[k][1]["peak_winding_current_a"] for k in ("res0", "res04", "nominal")}
    steady = cases["nominal"][1]["last_cycle_peak_current_a"]
    assert peak["res0"] > 1.5 * steady  # worst closing angle alone already exceeds the load peak
    assert peak["res0"] < peak["res04"] < peak["nominal"]
    assert peak["nominal"] > 1.2 * peak["res0"]
    assert 3.0 <= cases["nominal"][1]["peak_winding_current_pu"] <= 12.0
    # A lower air-core inductance gives a larger saturated current.
    assert cases["strong_sat"][1]["peak_winding_current_a"] > peak["nominal"]


@needs_ngspice
def test_inrush_decays_over_window(cases) -> None:
    for name in ("nominal", "res0"):
        s = cases[name][1]
        peaks = s["cycle_peak_current_a"]
        assert len(peaks) >= 100
        assert all(b <= a * 1.01 for a, b in zip(peaks, peaks[1:])), name  # per-cycle envelope never grows
        assert peaks[0] > peaks[5] > peaks[20] > peaks[60]
        assert peaks[-1] < 0.35 * peaks[0]
        assert s["last_cycle_peak_current_a"] == pytest.approx(peaks[-1], rel=0.01)


@needs_ngspice
def test_tap_sag_is_measured_below_pre_close_rms(cases) -> None:
    rows, s = cases["nominal"]
    assert len(rows) == 9
    for row in rows:
        assert row["sag_pct"] == pytest.approx((row["pre_close_rms_v"] - row["min_one_cycle_rms_v"]) / row["pre_close_rms_v"] * 100.0)
        assert 0 < row["sag_pct"] < 20
    # Independent recomputation from the raw trace (tap 1, phase A, one cycle before closing).
    header, data = read_trace(Path(s["trace"]))
    t, v = data[:, 0], data[:, 4]
    assert header[4].lower() == "v(tap1_a)"
    window = (t >= CFG.closing_time_s - 1 / CFG.frequency_hz + 1e-9) & (t < CFG.closing_time_s - 1e-9)
    assert float(np.sqrt(np.mean(v[window] ** 2))) == pytest.approx(rows[0]["pre_close_rms_v"], rel=2e-3)
    # Regulation is excluded: pre-close RMS is well below nominal, yet sag is not inflated by that gap.
    assert rows[0]["pre_close_rms_v"] < CFG.primary_line_v * 0.995
    assert s["maximum_tap_sag_pct"] < 10


@needs_ngspice
def test_tap_sag_grows_with_source_impedance_and_residual_flux(cases) -> None:
    sag = {k: cases[k][1]["maximum_tap_sag_pct"] for k in ("res0", "res04", "nominal", "weak_source")}
    assert 0 < sag["res0"] < sag["res04"] < sag["nominal"]
    assert sag["weak_source"] > sag["nominal"]


@needs_ngspice
def test_six_closing_angles_complete_and_are_three_phase_symmetric(tmp_path: Path) -> None:
    _, summaries = run_sweep(closing_angles_deg=(0, 30, 60, 90, 120, 150), work_dir=tmp_path, ngspice=NGSPICE)
    assert [item["closing_angle_deg"] for item in summaries] == [0, 30, 60, 90, 120, 150]
    peaks = [item["peak_winding_current_a"] for item in summaries]
    assert max(peaks) > 1.05 * min(peaks)
    assert peaks[0] == pytest.approx(peaks[2], rel=1e-3)
    assert peaks[1] == pytest.approx(peaks[3], rel=1e-3)
    table = format_summary_table(summaries)
    assert len(table.splitlines()) == 7
