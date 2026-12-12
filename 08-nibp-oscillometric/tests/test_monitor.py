"""The closed-loop monitor: state machine, servo, safety stops, re-inflation, conditions."""

import numpy as np
import pytest

from nibp_sim import monitor
from nibp_sim.analyze import CharacteristicRatios, Status
from nibp_sim.cuff import Faults
from nibp_sim.monitor import (MonitorConfig, NibpMonitor, PHASE_DEFLATE, PHASE_EXHAUST,
                              PHASE_HOLD, PHASE_INFLATE, _Servo, concat_traces)
from nibp_sim.physiology import Subject

TEXTBOOK = CharacteristicRatios(0.55, 0.85, 0.0)
MON = NibpMonitor(MonitorConfig(ratios=TEXTBOOK))


def healthy_subject(**overrides):
    base = dict(sbp_mmhg=124.0, dbp_mmhg=82.0, hr_bpm=72.0, tissue_offset_mmhg=0.0,
                pulse_volume_ml=7.0, resp_sbp_amp_mmhg=2.5, resp_dbp_amp_mmhg=1.8,
                resp_rate_hz=0.25, rsa_frac=0.05, hrv_frac=0.06)
    base.update(overrides)
    return Subject(**base)


def test_healthy_reading_close_to_truth_and_reproducible():
    result = MON.run(healthy_subject(), seed=4100)
    assert result.has_reading
    assert abs(result.sbp_mmhg - 124.0) <= 15.0
    assert abs(result.map_mmhg - 96.0) <= 12.0
    assert abs(result.dbp_mmhg - 82.0) <= 15.0
    assert result.status == Status.OK
    assert result.n_inflations == 1
    again = MON.run(healthy_subject(), seed=4100)
    other = MON.run(healthy_subject(), seed=4110)
    assert (result.sbp_mmhg, result.map_mmhg, result.dbp_mmhg) == \
           (again.sbp_mmhg, again.map_mmhg, again.dbp_mmhg)   # same seed reproduces exactly
    assert other.sbp_mmhg != result.sbp_mmhg                   # a new seed differs


def test_healthy_cycle_event_sequence_and_phases():
    result = MON.run(healthy_subject(), seed=4101)
    trace = result.traces[0]
    codes = [code for _, code, _ in trace.events]
    for expected in ("INFLATE_START", "INFLATE_END", "DEFLATE_START", "DEFLATE_END", "EXHAUST_END"):
        assert expected in codes
    assert codes.index("INFLATE_START") < codes.index("INFLATE_END") < codes.index("DEFLATE_START")
    assert set(np.unique(trace.phase)) == {PHASE_INFLATE, PHASE_HOLD, PHASE_DEFLATE, PHASE_EXHAUST}
    assert trace.max_pressure_mmhg <= 170.0
    assert 2.75 <= result.deflation_rate_mmhg_s <= 3.25     # servo held the commanded bleed


def test_moderate_motion_flagged_reading_kept():
    clean = MON.run(healthy_subject(), seed=4200)
    motion = MON.run(healthy_subject(), seed=4200,
                     faults=Faults(motion_start_s=44.0, motion_stop_s=50.0, motion_amp_mmhg=18.0))
    assert motion.status & Status.MOTION
    assert motion.has_reading
    shift = max(abs(motion.sbp_mmhg - clean.sbp_mmhg), abs(motion.map_mmhg - clean.map_mmhg),
                abs(motion.dbp_mmhg - clean.dbp_mmhg))
    assert shift <= 6.0


def test_severe_motion_reading_withheld():
    result = MON.run(healthy_subject(), seed=4201,
                     faults=Faults(motion_start_s=18.0, motion_stop_s=36.0, motion_amp_mmhg=25.0))
    assert result.status & Status.MOTION
    assert not result.has_reading


def test_arrhythmia_flagged_reading_kept():
    result = MON.run(healthy_subject(arrhythmia=True), seed=4202)
    assert result.status & Status.ARRHYTHMIA
    assert result.has_reading
    from nibp_sim import irregularity_index
    assert irregularity_index(result.beat_intervals_s) > 0.15


def test_weak_pulse_reading_withheld():
    result = MON.run(healthy_subject(), seed=4203, faults=Faults(weak_pulse_factor=0.2))
    assert result.status & Status.WEAK_PULSE
    assert result.moa_mmhg < 0.35
    assert not result.has_reading


def test_cuff_leak_aborts():
    healthy = MON.run(healthy_subject(), seed=4204)
    result = MON.run(healthy_subject(), seed=4204, faults=Faults(leak_conductance=0.05))
    assert result.status & Status.LEAK
    assert not result.has_reading
    assert result.duration_s < healthy.duration_s


def test_kinked_hose_aborts_before_the_cycle_limit():
    result = MON.run(healthy_subject(), seed=4205, faults=Faults(kink_valve_factor=0.01))
    assert result.status & Status.KINKED_HOSE
    assert not result.has_reading
    assert result.duration_s < 120.0


def test_pump_runaway_stops_at_the_overpressure_limit():
    result = MON.run(healthy_subject(), seed=4206,
                     faults=Faults(pump_stuck_on=True, valve_ignored=True))
    assert result.status & Status.OVERPRESSURE
    assert not result.has_reading
    assert result.max_pressure_mmhg <= 302.0
    assert result.duration_s < 120.0


def test_hypertensive_reinflates_then_reads():
    """185/110: first cycle fails to occlude, re-inflate to 225, then a reading.

    Mirrors main.py's C23 (same subject, seed 8103 + 5 = 8108). The SBP/DBP error limit is
    the wide-pulse-pressure allowance (12 mmHg): the fixed-ratio method's known weak spot on
    a 75 mmHg pulse pressure; MAP comes from the peak and is held to 8 mmHg.
    """
    result = MON.run(healthy_subject(sbp_mmhg=185.0, dbp_mmhg=110.0, hr_bpm=80.0), seed=8108)
    assert result.status & Status.REINFLATED
    assert result.n_inflations == 2
    assert result.has_reading
    map_true = 110.0 + (185.0 - 110.0) / 3.0
    assert abs(result.map_mmhg - map_true) <= 8.0
    assert max(abs(result.sbp_mmhg - 185.0), abs(result.dbp_mmhg - 110.0)) <= 12.0

    config = MonitorConfig(ratios=TEXTBOOK, allow_reinflate=False)
    single = NibpMonitor(config).run(healthy_subject(sbp_mmhg=185.0, dbp_mmhg=110.0, hr_bpm=80.0),
                                     seed=8108)
    assert single.n_inflations == 1
    assert not single.status & Status.REINFLATED   # the config switch disables the second cycle


def test_hypotension_flagged_reading_kept():
    result = MON.run(healthy_subject(sbp_mmhg=74.0, dbp_mmhg=42.0, hr_bpm=70.0), seed=4208)
    assert result.status & Status.HYPOTENSION
    assert result.has_reading
    map_true = 42.0 + (74.0 - 42.0) / 3.0
    assert max(abs(result.sbp_mmhg - 74.0), abs(result.map_mmhg - map_true),
               abs(result.dbp_mmhg - 42.0)) <= 8.0


def test_cycle_time_limit_aborts():
    config = MonitorConfig(ratios=TEXTBOOK, max_cycle_time_s=30.0)
    result = NibpMonitor(config).run(healthy_subject(), seed=4209)
    assert result.status & Status.TIMEOUT
    assert not result.has_reading
    assert result.duration_s <= 40.0   # ~30 s to the abort plus the fast exhaust of ~100 mmHg


def test_servo_conductance_follows_equation_18_and_clamps():
    config = MonitorConfig()
    servo = _Servo(config)
    for i in range(150):                      # 3 s of nominal 3 mmHg/s deflation at 50 Hz
        servo.observe(i / 50.0, 150.0 - 3.0 * i / 50.0)
    assert servo.rate_mmhg_s == pytest.approx(3.0, abs=0.1)
    assert servo.trim == pytest.approx(0.0, abs=1e-6)   # no model error, no trim
    expected = (config.deflation_rate_mmhg_s
                * float(monitor.cuff.cuff_compliance_ml_mmhg(150.0)) / 150.0)
    assert servo.conductance(150.0) == pytest.approx(expected, abs=1e-9)
    assert 0.0 <= servo.conductance(150.0) <= monitor.cuff.VALVE_G_MAX

    runaway = _Servo(MonitorConfig())
    for i in range(300):                      # 6 s at 20 mmHg/s: far above the command
        runaway.observe(i / 50.0, 160.0 - 20.0 * i / 50.0)
    assert runaway.trim == pytest.approx(monitor.SERVO_TRIM_MIN)   # anti-windup clamp reached


def test_concat_traces_offsets_time_and_events():
    t1 = monitor.Trace(np.array([0.0, 0.02, 0.04]), np.array([1.0, 2.0, 3.0]),
                       np.array([PHASE_INFLATE] * 3, dtype=np.int8), 50.0,
                       [(0.0, "INFLATE_START", "a")], 3.0)
    t2 = monitor.Trace(np.array([0.0, 0.02]), np.array([4.0, 5.0]),
                       np.array([PHASE_DEFLATE] * 2, dtype=np.int8), 50.0,
                       [(0.0, "DEFLATE_START", "b")], 5.0)
    joined = concat_traces([t1, t2])
    assert joined.pressure_mmhg.tolist() == [1.0, 2.0, 3.0, 4.0, 5.0]
    assert joined.time_s[3] == pytest.approx(0.04 + 1.0 / 50.0)
    assert [(t, code) for t, code, _ in joined.events] == [(0.0, "INFLATE_START"),
                                                           (0.06, "DEFLATE_START")]
    assert joined.max_pressure_mmhg == 5.0


@pytest.mark.parametrize("kwargs", [
    dict(fs_hz=10.0),
    dict(inflation_target_mmhg=50.0),
    dict(overpressure_limit_mmhg=100.0),
    dict(bleed_stop_mmhg=2.0),
    dict(deflation_rate_mmhg_s=6.0, rate_max_mmhg_s=5.0),   # leak limit below the command
])
def test_monitor_config_validation_rejects_nonsense(kwargs):
    with pytest.raises(ValueError):
        MonitorConfig(**kwargs)
