"""Three-phase harmonic spectrum and radial data-center bus screening tool."""

from __future__ import annotations

import argparse
import csv
import json
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np


CURRENT_LIMIT_ROWS = (
    {"ratio_max": 20.0, "bands_pct_il": (4.0, 2.0, 1.5, 0.6, 0.3), "tdd_pct_il": 5.0},
    {"ratio_max": 50.0, "bands_pct_il": (7.0, 3.5, 2.5, 1.0, 0.5), "tdd_pct_il": 8.0},
    {"ratio_max": 100.0, "bands_pct_il": (10.0, 4.5, 4.0, 1.5, 0.7), "tdd_pct_il": 12.0},
    {"ratio_max": 1000.0, "bands_pct_il": (12.0, 5.5, 5.0, 2.0, 1.0), "tdd_pct_il": 15.0},
    {"ratio_max": float("inf"), "bands_pct_il": (15.0, 7.0, 6.0, 2.5, 1.4), "tdd_pct_il": 20.0},
)
HARMONIC_BANDS = ((2, 10), (11, 16), (17, 22), (23, 34), (35, 50))


@dataclass(frozen=True)
class Scenario:
    voltage_ll_v: float = 480.0
    fundamental_hz: float = 60.0
    cycles: int = 10
    samples_per_cycle: int = 1024
    rack_count: int = 24
    rack_load_min_kw: float = 75.0
    rack_load_max_kw: float = 125.0
    fundamental_power_factor: float = 0.99
    short_circuit_mva: float = 20.0
    diversity_phase_jitter_rad: float = 0.14
    seed: int = 19


@dataclass(frozen=True)
class Network:
    # Per-phase Thevenin and radial branch R/X at the fundamental, in ohms.
    source_r_ohm: float = 0.0025
    source_x_ohm: float = 0.008
    transformer_r_ohm: float = 0.003
    transformer_x_ohm: float = 0.014
    pdu_r_ohm: float = 0.0012
    pdu_x_ohm: float = 0.004
    busway_r_ohm: float = 0.0015
    busway_x_ohm: float = 0.0035
    rack_drop_r_ohm: float = 0.001
    rack_drop_x_ohm: float = 0.0018
    source_voltage_harmonics_pct: tuple[tuple[int, float], ...] = ((5, 0.2), (7, 0.15))


DEFAULT_HARMONIC_PROFILE_PU = ((3, 0.62), (5, 0.34), (7, 0.17), (9, 0.13), (11, 0.09), (13, 0.07), (17, 0.04), (19, 0.03), (23, 0.02), (25, 0.015))
PHASE_NAMES = ("A", "B", "C")


def validate(scenario: Scenario, network: Network, profile: tuple[tuple[int, float], ...]) -> None:
    positive = {
        "voltage_ll_v": scenario.voltage_ll_v,
        "fundamental_hz": scenario.fundamental_hz,
        "cycles": scenario.cycles,
        "samples_per_cycle": scenario.samples_per_cycle,
        "rack_count": scenario.rack_count,
        "rack_load_min_kw": scenario.rack_load_min_kw,
        "rack_load_max_kw": scenario.rack_load_max_kw,
        "short_circuit_mva": scenario.short_circuit_mva,
    }
    for name, value in positive.items():
        if not np.isfinite(value) or value <= 0:
            raise ValueError(f"{name} must be finite and > 0")
    if not isinstance(scenario.cycles, int) or not isinstance(scenario.samples_per_cycle, int):
        raise ValueError("cycles and samples_per_cycle must be integers")
    if scenario.samples_per_cycle < 128 or scenario.cycles < 1:
        raise ValueError("use at least 128 samples per cycle and one cycle")
    if scenario.rack_load_max_kw < scenario.rack_load_min_kw:
        raise ValueError("rack_load_max_kw must be >= rack_load_min_kw")
    if not 0 < scenario.fundamental_power_factor <= 1:
        raise ValueError("fundamental_power_factor must be in (0, 1]")
    if scenario.diversity_phase_jitter_rad < 0:
        raise ValueError("diversity_phase_jitter_rad must be >= 0")
    if not np.isfinite(scenario.diversity_phase_jitter_rad):
        raise ValueError("diversity_phase_jitter_rad must be finite")
    for field, value in asdict(network).items():
        if field.endswith("_ohm") and (not np.isfinite(value) or value < 0):
            raise ValueError(f"{field} must be finite and >= 0")
    if any(h < 2 or h > 50 or pct < 0 or not np.isfinite(pct) for h, pct in network.source_voltage_harmonics_pct):
        raise ValueError("source voltage harmonics must use orders 2..50 and finite non-negative percentages")
    if any(h < 2 or h > 50 or a < 0 or not np.isfinite(a) for h, a in profile):
        raise ValueError("current harmonic profile must use orders 2..50 and finite non-negative ratios")
    if len({h for h, _ in profile}) != len(profile):
        raise ValueError("current harmonic orders must be unique")


def _spectrum_from_wave(wave: np.ndarray, samples_per_cycle: int, max_harmonic: int = 50) -> np.ndarray:
    """Return RMS complex phasors for h=0..max_harmonic from a coherent window."""
    if wave.ndim != 1 or len(wave) % samples_per_cycle:
        raise ValueError("waveform must be one-dimensional and contain whole cycles")
    spectrum_peak = np.fft.rfft(wave) * (2.0 / len(wave))
    cycles = len(wave) // samples_per_cycle
    bins = np.arange(max_harmonic + 1) * cycles
    if bins[-1] >= len(spectrum_peak):
        raise ValueError("samples_per_cycle is too small for the requested harmonic range")
    return spectrum_peak[bins] / np.sqrt(2.0)


def current_spectra(
    scenario: Scenario | None = None,
    profile: tuple[tuple[int, float], ...] = DEFAULT_HARMONIC_PROFILE_PU,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Synthesize nonlinear rack currents, FFT them, and return (loads, h, phasors).

    Phasor array dimensions are [phase, rack, harmonic]. All phasors are RMS.
    The input wave is coherent over an integer number of fundamental cycles.
    """
    scenario = scenario or Scenario()
    validate(scenario, Network(), profile)
    rng = np.random.default_rng(scenario.seed)
    samples = scenario.cycles * scenario.samples_per_cycle
    sample = np.arange(samples) / scenario.samples_per_cycle
    loads_kw = rng.uniform(scenario.rack_load_min_kw, scenario.rack_load_max_kw, scenario.rack_count)
    fundamental_a_rms = loads_kw * 1000.0 / (np.sqrt(3.0) * scenario.voltage_ll_v * scenario.fundamental_power_factor)
    phase_angles = np.array([0.0, -2.0 * np.pi / 3.0, 2.0 * np.pi / 3.0])
    waves = np.zeros((3, scenario.rack_count, samples), dtype=float)
    pf_angle = np.arccos(scenario.fundamental_power_factor)
    for phase_idx, base_phase in enumerate(phase_angles):
        for rack_idx, i1_rms in enumerate(fundamental_a_rms):
            fundamental_jitter = rng.normal(0.0, scenario.diversity_phase_jitter_rad)
            waves[phase_idx, rack_idx] = np.sqrt(2.0) * i1_rms * np.sin(
                2.0 * np.pi * sample + base_phase - pf_angle + fundamental_jitter
            )
            for order, ratio in profile:
                # Harmonic sequence follows h times the phase displacement;
                # triplen components therefore align across phases in neutral.
                jitter = rng.normal(0.0, scenario.diversity_phase_jitter_rad)
                angle = order * (base_phase - pf_angle) + jitter
                waves[phase_idx, rack_idx] += np.sqrt(2.0) * i1_rms * ratio * np.sin(
                    2.0 * np.pi * order * sample + angle
                )
    spectrum_peak = np.fft.rfft(waves, axis=-1) * (2.0 / samples)
    bins = np.arange(51) * scenario.cycles
    phasors = spectrum_peak[..., bins] / np.sqrt(2.0)
    return loads_kw, np.arange(51), phasors


def _source_phasors(scenario: Scenario, network: Network, harmonic_count: int = 51) -> np.ndarray:
    source = np.zeros((3, harmonic_count), dtype=complex)
    v_phase = scenario.voltage_ll_v / np.sqrt(3.0)
    phase_angle = np.array([0.0, -2.0 * np.pi / 3.0, 2.0 * np.pi / 3.0])
    for p in range(3):
        source[p, 1] = -1j * v_phase * np.exp(1j * phase_angle[p])
        for order, pct in network.source_voltage_harmonics_pct:
            if 2 <= order <= 50 and pct >= 0:
                source[p, order] = -1j * v_phase * pct / 100.0 * np.exp(1j * order * phase_angle[p])
    return source


def _z_harmonic(r_ohm: float, x_ohm: float, order: int) -> complex:
    return r_ohm * np.sqrt(order) + 1j * order * x_ohm


def limit_row(isc_over_il: float) -> dict[str, Any]:
    if not np.isfinite(isc_over_il) or isc_over_il <= 0:
        raise ValueError("Isc/IL must be finite and > 0")
    for row in CURRENT_LIMIT_ROWS:
        if isc_over_il < row["ratio_max"]:
            return row
    return CURRENT_LIMIT_ROWS[-1]


def _current_band_limit(order: int, row: dict[str, Any]) -> float:
    idx = next(i for i, (lo, hi) in enumerate(HARMONIC_BANDS) if lo <= order <= hi)
    limit = float(row["bands_pct_il"][idx])
    if order <= 6 and order % 2 == 0:
        limit *= 0.5
    return limit


def analyze(
    scenario: Scenario | None = None,
    network: Network | None = None,
    profile: tuple[tuple[int, float], ...] = DEFAULT_HARMONIC_PROFILE_PU,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    scenario, network = scenario or Scenario(), network or Network()
    validate(scenario, network, profile)
    loads_kw, harmonics, rack_i = current_spectra(scenario, profile)
    total_i = rack_i.sum(axis=1)
    neutral_i = total_i.sum(axis=0)
    zone_count = 3
    rack_zones = np.arange(scenario.rack_count) % zone_count
    zone_i = np.zeros((3, zone_count, 51), dtype=complex)
    for rack, zone in enumerate(rack_zones):
        zone_i[:, zone, :] += rack_i[:, rack, :]
    pcc_i_l = float(np.max(np.abs(total_i[:, 1])))
    isc_a = scenario.short_circuit_mva * 1e6 / (np.sqrt(3.0) * scenario.voltage_ll_v)
    ratio = isc_a / pcc_i_l
    current_limits = limit_row(ratio)
    source = _source_phasors(scenario, network)
    node_v: dict[str, np.ndarray] = {"pcc": np.zeros((3, 51), dtype=complex)}
    node_v["transformer_secondary"] = np.zeros((3, 51), dtype=complex)
    for zone in range(zone_count):
        node_v[f"pdu_zone_{zone + 1}"] = np.zeros((3, 51), dtype=complex)
        node_v[f"busway_zone_{zone + 1}"] = np.zeros((3, 51), dtype=complex)
    for rack in range(scenario.rack_count):
        node_v[f"rack_{rack + 1:02d}"] = np.zeros((3, 51), dtype=complex)

    for phase in range(3):
        for h in range(1, 51):
            node_v["pcc"][phase, h] = source[phase, h] - total_i[phase, h] * _z_harmonic(network.source_r_ohm, network.source_x_ohm, h)
            node_v["transformer_secondary"][phase, h] = node_v["pcc"][phase, h] - total_i[phase, h] * _z_harmonic(network.transformer_r_ohm, network.transformer_x_ohm, h)
            for zone in range(zone_count):
                pdu = f"pdu_zone_{zone + 1}"
                busway = f"busway_zone_{zone + 1}"
                node_v[pdu][phase, h] = node_v["transformer_secondary"][phase, h] - zone_i[phase, zone, h] * _z_harmonic(network.pdu_r_ohm, network.pdu_x_ohm, h)
                node_v[busway][phase, h] = node_v[pdu][phase, h] - zone_i[phase, zone, h] * _z_harmonic(network.busway_r_ohm, network.busway_x_ohm, h)
                for rack, rack_zone in enumerate(rack_zones):
                    if rack_zone == zone:
                        node_v[f"rack_{rack + 1:02d}"][phase, h] = node_v[busway][phase, h] - rack_i[phase, rack, h] * _z_harmonic(network.rack_drop_r_ohm, network.rack_drop_x_ohm, h)

    voltage_limits = {"individual_pct": 5.0, "thd_pct": 8.0}
    rows: list[dict[str, Any]] = []
    pcc_current_checks = []
    pcc_voltage_checks = []
    current_tdd = []
    pcc_v_individual_max = 0.0
    pcc_v_thd = []
    for phase in range(3):
        i_pct = np.zeros(51)
        i_pct[1:] = np.abs(total_i[phase, 1:]) / pcc_i_l * 100.0
        i_tdd = float(np.sqrt(np.sum(np.abs(total_i[phase, 2:51]) ** 2)) / pcc_i_l * 100.0)
        current_tdd.append(i_tdd)
        for h in range(2, 51):
            limit = _current_band_limit(h, current_limits)
            passed = i_pct[h] <= limit
            pcc_current_checks.append(passed)
            rows.append({"node": "PCC", "phase": PHASE_NAMES[phase], "harmonic": h, "current_a_rms": float(abs(total_i[phase, h])), "current_pct_il": float(i_pct[h]), "current_limit_pct_il": limit, "current_pass": bool(passed), "voltage_v_rms": float(abs(node_v["pcc"][phase, h])), "voltage_pct_fundamental": float(abs(node_v["pcc"][phase, h]) / max(abs(node_v["pcc"][phase, 1]), 1e-12) * 100.0), "voltage_limit_pct": voltage_limits["individual_pct"]})
        v_fund = max(abs(node_v["pcc"][phase, 1]), 1e-12)
        v_pct = np.abs(node_v["pcc"][phase, 2:51]) / v_fund * 100.0
        pcc_v_individual_max = max(pcc_v_individual_max, float(np.max(v_pct)))
        v_thd = float(np.sqrt(np.sum(np.abs(node_v["pcc"][phase, 2:51]) ** 2)) / v_fund * 100.0)
        pcc_v_thd.append(v_thd)
        pcc_voltage_checks.extend(v_pct <= voltage_limits["individual_pct"])
        # Per-node voltage spectra are included for diagnostics; only PCC is screenable.
        for node, voltage in node_v.items():
            if node == "pcc":
                continue
            fund = max(abs(voltage[phase, 1]), 1e-12)
            for h in range(2, 51):
                rows.append({"node": node, "phase": PHASE_NAMES[phase], "harmonic": h, "current_a_rms": None, "current_pct_il": None, "current_limit_pct_il": None, "current_pass": None, "voltage_v_rms": float(abs(voltage[phase, h])), "voltage_pct_fundamental": float(abs(voltage[phase, h]) / fund * 100.0), "voltage_limit_pct": None})
    for h in range(2, 51):
        rows.append({"node": "PCC_neutral", "phase": "N", "harmonic": h, "current_a_rms": float(abs(neutral_i[h])), "current_pct_il": None, "current_limit_pct_il": None, "current_pass": None, "voltage_v_rms": None, "voltage_pct_fundamental": None, "voltage_limit_pct": None})

    current_pass = all(pcc_current_checks) and max(current_tdd) <= current_limits["tdd_pct_il"]
    voltage_pass = all(pcc_voltage_checks) and max(pcc_v_thd) <= voltage_limits["thd_pct"]
    summary = {
        "standard_reference": "IEEE 519-2022 Table 1 voltage limits and Table 2 current limits, 120 V through 69 kV screening values",
        "screen_type": "single coherent synthetic steady-state snapshot; not a compliance determination",
        "pcc_voltage_class_v": scenario.voltage_ll_v,
        "rack_count": scenario.rack_count,
        "total_it_load_kw": float(np.sum(loads_kw)),
        "fundamental_current_demand_il_a": pcc_i_l,
        "short_circuit_current_isc_a": float(isc_a),
        "isc_over_il": ratio,
        "selected_current_limit_row": {"isc_over_il_max": current_limits["ratio_max"], "bands_pct_il": list(current_limits["bands_pct_il"]), "tdd_pct_il": current_limits["tdd_pct_il"]},
        "voltage_limits": voltage_limits,
        "pcc_voltage_thd_pct_by_phase": dict(zip(PHASE_NAMES, pcc_v_thd)),
        "pcc_voltage_individual_max_pct": pcc_v_individual_max,
        "pcc_voltage_screen_pass": bool(voltage_pass),
        "pcc_current_tdd_pct_il_by_phase": dict(zip(PHASE_NAMES, current_tdd)),
        "neutral_triplen_current_a_rms": {str(h): float(abs(neutral_i[h])) for h in range(3, 51, 3)},
        "pcc_current_screen_pass": bool(current_pass),
        "pcc_combined_screen_pass": bool(voltage_pass and current_pass),
        "harmonic_window_cycles": scenario.cycles,
        "samples_per_cycle": scenario.samples_per_cycle,
        "limitations": ["No 3 s or 10 min standard aggregation/percentile assessment", "No field waveform or utility PCC model", "Internal bus nodes are diagnostic, not IEEE 519 compliance locations", "Synthetic nonlinear PSU spectrum and impedances"],
    }
    return rows, summary


def write_results(output: Path, rows: list[dict[str, Any]], summary: dict[str, Any]) -> None:
    output.mkdir(parents=True, exist_ok=True)
    with (output / "harmonics.csv").open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    pcc = [r for r in rows if r["node"] == "PCC" and r["phase"] == "A"]
    orders = [r["harmonic"] for r in pcc]
    fig, ax = plt.subplots(figsize=(9, 4.8), constrained_layout=True)
    ax.stem(orders, [r["current_pct_il"] for r in pcc], linefmt="#176b87", markerfmt="o", basefmt=" ", label="PCC current (% IL)")
    ax.plot(orders, [r["current_limit_pct_il"] for r in pcc], color="#a54c39", linestyle="--", label="selected Table 2 individual screen")
    ax.set_xlabel("Harmonic order")
    ax.set_ylabel("Current distortion (% IL)")
    ax.set_title("Synthetic data-center PSU harmonic spectrum — PCC screen")
    ax.grid(alpha=0.25)
    ax.legend()
    fig.savefig(output / "pcc_harmonics.svg")
    plt.close(fig)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=Path("output/demo"))
    args = parser.parse_args(argv)
    rows, summary = analyze()
    write_results(args.out, rows, summary)
    print(
        f"PCC screening: V-THD max={max(summary['pcc_voltage_thd_pct_by_phase'].values()):.3f}% "
        f"({'pass' if summary['pcc_voltage_screen_pass'] else 'screen fail'}), "
        f"TDD max={max(summary['pcc_current_tdd_pct_il_by_phase'].values()):.1f}% IL "
        f"({'pass' if summary['pcc_current_screen_pass'] else 'screen fail'}); "
        f"Isc/IL={summary['isc_over_il']:.2f}"
    )
    print("This is a single-window model screen, not an IEEE 519 compliance determination.")
    print(f"Wrote {args.out / 'harmonics.csv'}, {args.out / 'summary.json'}, {args.out / 'pcc_harmonics.svg'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
