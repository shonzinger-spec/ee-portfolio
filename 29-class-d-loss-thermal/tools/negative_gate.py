"""Negative gate: each isolated mutant must cause a named validation failure.

A mutant is caught only when one or more named checks report FAIL.  A crash
is reported separately and never counts as a catch.  Each patch below breaks
one model safeguard while leaving the rest of the implementation intact.

    python3 tools/negative_gate.py
"""

from __future__ import annotations

import contextlib
import io
import sys
from dataclasses import replace
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import main  # noqa: E402
from class_d_amp import model as model_module  # noqa: E402


@contextlib.contextmanager
def patched(target, name, value):
    """Patch one attribute for the duration of one mutant run."""
    original = getattr(target, name)
    setattr(target, name, value)
    try:
        yield
    finally:
        setattr(target, name, original)


def two_level_pwm(reference: float, carrier_phase: float) -> int:
    """Mutant M1: remove the zero level from the three-level modulator."""
    return 1 if reference >= carrier_phase else -1


def no_gate_drive(
    gate_charge_c: float,
    gate_drive_voltage_v: float,
    gate_on_rate_hz: float,
) -> float:
    """Mutant M2: omit gate-drive supply power."""
    return 0.0


def no_eoss(eoss_per_transition_j: float, transition_rate_hz: float) -> float:
    """Mutant M3: omit the explicit Eoss transition loss."""
    return 0.0


def no_output_capacitance(
    output_capacitance_f: float,
    dc_bus_voltage_v: float,
    transition_rate_hz: float,
) -> float:
    """Mutant M4: omit output-capacitance charging loss."""
    return 0.0


def no_core_proxy(
    config,
    ripple_current_a: float,
) -> tuple[float, float]:
    """Mutant M5: force the empirical core-loss proxy to zero."""
    return 0.0, 0.0


def no_ripple(config, current_trace) -> float:
    """Mutant M6: mismeasure the per-cycle inductor ripple as zero."""
    return 0.0


def no_temperature_feedback(
    rds_on_25c_ohm: float,
    temperature_coefficient_per_c: float,
    junction_temperature_c: float,
) -> float:
    """Mutant M7: ignore the Rds(on) temperature coefficient."""
    return rds_on_25c_ohm


def no_stored_energy(config, *args) -> float:
    """Mutant M8: omit the LC stored-energy term from the ledger."""
    return 0.0


def reversed_load_sweep(config, load_resistances_ohm):
    """Mutant M9: return the load sweep in the wrong order."""
    return [
        model_module.simulate_amplifier(
            replace(config, load_resistance_ohm=load_ohm)
        )
        for load_ohm in reversed(load_resistances_ohm)
    ]


def fixed_efficiency(output_power_w: float, total_input_power_w: float) -> float:
    """Mutant M10: report a fixed efficiency instead of the power ratio."""
    return 100.0


def no_conduction_duty(
    hot_rds_on_ohm: float,
    conduction_interval_rms_current_a: float,
    conduction_duty_factor: float,
) -> float:
    """Mutant M11: omit the conduction duty factor."""
    return hot_rds_on_ohm * conduction_interval_rms_current_a**2


def carrier_fundamental_bin(config, sample_count: int) -> int:
    """Mutant M12: mistake the carrier bin for the audio fundamental."""
    return config.switch_cycles_per_audio_cycle


def doubled_source_transition(
    config,
    ideal_bridge_port_power_w: float,
    high_side_rms_current_a: float,
    low_side_rms_current_a: float,
    high_transition_rate_hz: float,
    low_transition_rate_hz: float,
    high_side_hot_rds_on_ohm: float,
    low_side_hot_rds_on_ohm: float,
) -> tuple[float, float, float]:
    """Mutant M13: double-count source-side transition energy."""
    source_side_conduction_w = (
        high_side_hot_rds_on_ohm * high_side_rms_current_a**2
        + low_side_hot_rds_on_ohm * low_side_rms_current_a**2
    )
    source_side_eoss_w = (
        config.device.eoss_per_transition_j
        * (high_transition_rate_hz + low_transition_rate_hz)
    )
    source_side_output_capacitance_w = (
        0.5
        * config.device.dc_bus_voltage_v**2
        * (
            config.device.high_side_output_capacitance_f
            * high_transition_rate_hz
            + config.device.low_side_output_capacitance_f
            * low_transition_rate_hz
        )
    )
    source_side_transition_w = 2.0 * (
        source_side_eoss_w + source_side_output_capacitance_w
    )
    dc_bus_input_w = (
        ideal_bridge_port_power_w
        + source_side_conduction_w
        + source_side_transition_w
    )
    return (
        dc_bus_input_w,
        source_side_conduction_w,
        source_side_transition_w,
    )


def series_case_path(config) -> float:
    """Mutant M14: treat the two case-to-ambient paths as series."""
    return (
        config.thermal.case_to_ambient_c_per_w
        + config.thermal.ambient_convection_c_per_w
    )


def no_inductor_copper_loss(
    series_resistance_ohm: float,
    inductor_current_a,
) -> float:
    """Mutant M15: omit the reported inductor copper-loss bucket."""
    return 0.0


def no_capacitor_esr_loss(
    capacitor_esr_ohm: float,
    capacitor_current_a,
) -> float:
    """Mutant M16: omit the reported capacitor ESR-loss bucket."""
    return 0.0


MUTANTS = [
    ("M1", "three-level PWM zero state removed", "P01", lambda: patched(model_module, "_pwm_state", two_level_pwm)),
    ("M2", "gate-drive supply loss omitted", "L04", lambda: patched(model_module, "_device_gate_drive_power", no_gate_drive)),
    ("M3", "per-device Eoss loss omitted", "L05", lambda: patched(model_module, "_device_eoss_power", no_eoss)),
    ("M4", "output-capacitance loss omitted", "L06", lambda: patched(model_module, "_device_output_capacitance_power", no_output_capacitance)),
    ("M5", "empirical core-loss proxy forced to zero", "L07", lambda: patched(model_module, "_core_loss_proxy", no_core_proxy)),
    ("M6", "inductor ripple mismeasured as zero", "L07", lambda: patched(model_module, "_average_boundary_ripple_per_switch_cycle", no_ripple)),
    ("M7", "Rds(on) temperature feedback disabled", "T03", lambda: patched(model_module, "_hot_rds_on", no_temperature_feedback)),
    ("M8", "LC stored-energy term omitted", "Q08", lambda: patched(model_module, "_energy_storage_rate", no_stored_energy)),
    ("M9", "load-sweep order reversed", "S01", lambda: patched(main, "sweep_loads", reversed_load_sweep)),
    ("M10", "efficiency power ratio replaced", "Q07", lambda: patched(model_module, "_efficiency_percent", fixed_efficiency)),
    ("M11", "device conduction duty factor omitted", "L09", lambda: patched(model_module, "_duty_weighted_conduction_loss", no_conduction_duty)),
    ("M12", "carrier bin used as audio fundamental", "Q11", lambda: patched(model_module, "_audio_fundamental_bin", carrier_fundamental_bin)),
    ("M13", "source transition power double-counted", "E03", lambda: patched(model_module, "_source_bus_input_power_w", doubled_source_transition)),
    ("M14", "case thermal paths changed to series", "T05", lambda: patched(model_module, "_case_to_ambient_path_c_per_w", series_case_path)),
    ("M15", "inductor copper-loss bucket omitted", "L11", lambda: patched(model_module, "_inductor_copper_loss_w", no_inductor_copper_loss)),
    ("M16", "capacitor ESR-loss bucket omitted", "L12", lambda: patched(model_module, "_capacitor_esr_loss_w", no_capacitor_esr_loss)),
]


def run_mutant(make_patch):
    """Return failed check IDs and any crash text for one mutant."""
    buffer = io.StringIO()
    try:
        with make_patch(), contextlib.redirect_stdout(buffer):
            results, _metrics = main.run_checks()
    except Exception as exc:  # noqa: BLE001 - a crash is a separate outcome
        return None, f"{type(exc).__name__}: {exc}"
    return [result.check_id for result in results if not result.passed], None


def main_gate() -> int:
    """Run the baseline and every isolated mutant."""
    print("Class-D loss and thermal model 29 - negative gate")
    print("a mutant counts as caught only when a named check reports FAIL")
    baseline_failed, baseline_crash = run_mutant(contextlib.nullcontext)
    if baseline_crash or baseline_failed:
        print(
            "baseline: "
            + (f"crashed: {baseline_crash}" if baseline_crash else "FAILING " + ", ".join(baseline_failed))
        )
        return 1
    print("baseline: all checks pass")

    caught = 0
    for mutant_id, description, expected_check, make_patch in MUTANTS:
        failed, crash = run_mutant(make_patch)
        if crash:
            print(f"  {mutant_id:<4s} {description:<46s} {'CRASHED':<10s} {crash}")
            continue
        expected_caught = expected_check in failed
        caught += bool(expected_caught)
        verdict = "caught" if expected_caught else "NOT CAUGHT"
        print(
            f"  {mutant_id:<4s} {description:<46s} {verdict:<10s} "
            f"failing: {', '.join(failed) if failed else '-'}"
        )

    print(f"\n{caught}/{len(MUTANTS)} mutants caught")
    return 0 if caught == len(MUTANTS) else 1


if __name__ == "__main__":
    raise SystemExit(main_gate())
