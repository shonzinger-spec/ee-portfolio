"""Cuff pneumatics: compliance, pump, valve, leak, kink, relief, sensor, motion model."""

import numpy as np
import pytest

from nibp_sim.cuff import (ADC_STEP_MMHG, CUFF_VOLUME_ML, CuffPlant, Faults, P_ATM_MMHG,
                           Q_PUMP_ML_S, RELIEF_CONDUCTANCE, SENSOR_NOISE_SD_MMHG,
                           VALVE_G_EXHAUST, VALVE_G_MAX, C_WALL0_ML_MMHG, WALL_SCALE_MMHG,
                           cuff_compliance_ml_mmhg, motion_waveform_mmhg, quantise_sensor_mmhg)

FS = 50.0
DT = 1.0 / FS


def test_compliance_matches_equation_8_and_stiffens():
    """C_total(P) = C_WALL0 exp(-P/WALL) + V/(P_ATM + P), equation (8), hand-evaluated."""
    for p in (0.0, 60.0, 120.0, 200.0):
        expected = (C_WALL0_ML_MMHG * np.exp(-p / WALL_SCALE_MMHG)
                    + CUFF_VOLUME_ML / (P_ATM_MMHG + p))
        assert cuff_compliance_ml_mmhg(p) == pytest.approx(expected, rel=1e-12)
    pressures = np.arange(0.0, 300.0, 10.0)
    compliance = cuff_compliance_ml_mmhg(pressures)
    assert np.all(np.diff(compliance) < 0.0)          # the cuff stiffens as it inflates
    assert compliance[0] > 1.8 * compliance[-1]


def test_volume_pulse_and_inflation_rate_follow_equation_9():
    """dP = dV / C_total(P) for a beat's volume, and Q_pump / C_total(P) under the pump."""
    plant = CuffPlant()
    while plant.pressure_mmhg < 118.0:
        plant.step(DT, True, 0.0)
    p_before = plant.pressure_mmhg
    dv = 0.8
    p_after = plant.step(DT, False, 0.0, arterial_dv_ml=dv)
    expected = dv / float(cuff_compliance_ml_mmhg(p_before))
    assert p_after - p_before == pytest.approx(expected, rel=0.02)

    plant = CuffPlant()
    times, pressures = [], []
    for i in range(150):                      # 3 s of pure inflation from 0
        times.append(plant.time_s)
        pressures.append(plant.step(DT, True, 0.0))
    mid = (np.array(pressures) > 20.0) & (np.array(pressures) < 80.0)
    rate = float(np.polyfit(np.array(times)[mid], np.array(pressures)[mid], 1)[0])
    assert rate == pytest.approx(Q_PUMP_ML_S / float(cuff_compliance_ml_mmhg(50.0)), rel=0.10)


def test_bleed_rate_valve_leak_and_kink():
    """Bleed rate = (G_valve + G_leak) x kink x P / C_total(P), equation (9) with faults."""
    p = 120.0
    healthy = CuffPlant(Faults())
    leaking = CuffPlant(Faults(leak_conductance=0.05))
    kinked = CuffPlant(Faults(kink_valve_factor=0.01))
    base = healthy.bleed_rate_mmhg_s(p, VALVE_G_MAX)
    assert base == pytest.approx(VALVE_G_MAX * p / float(cuff_compliance_ml_mmhg(p)), rel=1e-9)
    assert leaking.bleed_rate_mmhg_s(p, 0.0) == pytest.approx(0.05 * p / float(cuff_compliance_ml_mmhg(p)), rel=1e-9)
    assert kinked.bleed_rate_mmhg_s(p, VALVE_G_MAX) == pytest.approx(0.01 * base, rel=1e-9)


def test_pump_stuck_on_ignores_the_off_command():
    stuck = CuffPlant(Faults(pump_stuck_on=True))
    healthy = CuffPlant()
    for _ in range(50):                       # 1 s with the pump commanded OFF
        stuck.step(DT, False, 0.0)
        healthy.step(DT, False, 0.0)
    assert stuck.pressure_mmhg > 20.0
    assert healthy.pressure_mmhg == 0.0


def test_mechanical_relief_caps_a_runaway():
    """The last-resort relief valve (independent of software) holds the cuff near 330 mmHg."""
    plant = CuffPlant(Faults(pump_stuck_on=True, valve_ignored=True))
    for _ in range(50 * 40):                  # 40 s of runaway inflation
        plant.step(DT, True, 0.0)
        if plant.relief_open_s is not None and plant.time_s > plant.relief_open_s + 2.0:
            break
    assert plant.relief_open_s is not None
    assert plant.max_pressure_mmhg >= 325.0
    assert plant.max_pressure_mmhg < 345.0    # relief conductance 2.5 mL/(s mmHg) vents hard
    assert RELIEF_CONDUCTANCE * 330.0 > Q_PUMP_ML_S   # relief alone beats the pump


def test_exhaust_empties_the_cuff_and_pressure_stays_positive():
    plant = CuffPlant()
    while plant.pressure_mmhg < 150.0:
        plant.step(DT, True, 0.0)
    plant.exhaust()
    assert plant.pressure_mmhg <= 1.0
    assert VALVE_G_EXHAUST * 150.0 > Q_PUMP_ML_S      # exhaust path beats the pump at any pressure
    for _ in range(100):
        plant.step(DT, True, 0.0, arterial_dv_ml=-5.0)   # artery sucking volume out
        assert plant.pressure_mmhg >= 0.0


def test_creep_flow_starts_after_inflation_and_decays():
    plant = CuffPlant()
    plant.inflate_end_s = 10.0
    assert plant.creep_flow_ml_s(5.0) == 0.0
    assert plant.creep_flow_ml_s(10.0) == 0.0
    v_creep_over_tau = 3.0 / 6.0
    assert plant.creep_flow_ml_s(10.0 + 1e-9) == pytest.approx(v_creep_over_tau, rel=1e-6)
    assert plant.creep_flow_ml_s(16.0) == pytest.approx(v_creep_over_tau * np.exp(-1.0), rel=1e-6)


def test_sensor_model_noise_and_quantisation():
    rng = np.random.default_rng(11)
    truth = np.full(4000, 120.0)
    measured = quantise_sensor_mmhg(truth, rng)
    assert np.allclose(measured / ADC_STEP_MMHG, np.round(measured / ADC_STEP_MMHG))
    assert float(np.std(measured - truth)) == pytest.approx(SENSOR_NOISE_SD_MMHG, rel=0.25)
    assert abs(float(np.mean(measured)) - 120.0) < 0.05


def test_motion_waveform_confined_to_window():
    rng = np.random.default_rng(5)
    faults = Faults(motion_start_s=4.0, motion_stop_s=8.0, motion_amp_mmhg=18.0)
    t = np.arange(0.0, 20.0, DT)
    wave = motion_waveform_mmhg(t, faults, rng)
    outside = (t < 3.5) | (t > 8.5)
    assert np.all(wave[outside] == 0.0)
    inside = (t > 4.5) & (t < 7.5)
    assert np.max(np.abs(wave[inside])) > 5.0          # in-band tones at full amplitude
    assert np.max(np.abs(wave)) <= 18.0 * 1.9          # tones + impulses stay of the set scale
    assert np.all(motion_waveform_mmhg(t, Faults(), rng) == 0.0)


@pytest.mark.parametrize("kwargs", [
    dict(leak_conductance=-1.0),
    dict(kink_valve_factor=0.0),
    dict(motion_start_s=30.0, motion_stop_s=20.0, motion_amp_mmhg=10.0),
])
def test_fault_validation_rejects_impossible_faults(kwargs):
    with pytest.raises(ValueError):
        Faults(**kwargs)
