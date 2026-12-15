import json
import math

import numpy as np
import pytest

from scurve.io import load_moves, write_outputs
from scurve.planner import JointMove, plan_joint, plan_synchronized


def test_exact_seven_segment_profile_reaches_target_and_respects_limits():
    move = JointMove("axis", -0.2, 1.1, 0.8, 1.7, 7.0)
    plan = plan_joint(move)
    assert len(plan.segment_durations_s) == len(plan.segment_jerks) == 7
    assert plan.segment_jerks == (1.0, 0.0, -1.0, 0.0, -1.0, 0.0, 1.0)
    times = np.linspace(0.0, plan.duration_s, 20001)
    pos, vel, acc, jerk = plan.sample(times)
    assert pos[0] == pytest.approx(move.start_position)
    assert pos[-1] == pytest.approx(move.target_position, abs=1e-10)
    assert vel[0] == pytest.approx(0.0, abs=1e-10)
    assert vel[-1] == pytest.approx(0.0, abs=1e-9)
    assert acc[0] == pytest.approx(0.0, abs=1e-10)
    assert acc[-1] == pytest.approx(0.0, abs=1e-9)
    assert np.max(np.abs(vel)) <= move.max_velocity*(1+1e-8)
    assert np.max(np.abs(acc)) <= move.max_acceleration*(1+1e-8)
    assert np.max(np.abs(jerk)) <= move.max_jerk*(1+1e-8)


@pytest.mark.parametrize("distance", [1e-5, 0.02, 2.0, 100.0])
def test_triangular_trapezoidal_and_cruise_regimes_end_exactly(distance):
    move = JointMove("axis", 0.0, distance, 0.7, 1.2, 4.0)
    plan = plan_joint(move)
    pos, vel, acc, _ = plan.sample(np.linspace(0, plan.duration_s, 5001))
    assert pos[-1] == pytest.approx(distance, abs=1e-8)
    assert np.max(np.abs(vel)) <= move.max_velocity*(1+1e-8)
    assert np.max(np.abs(acc)) <= move.max_acceleration*(1+1e-8)
    assert plan.duration_s > 0


def test_reverse_direction_and_hold_joint_synchronize():
    moves = [JointMove("reverse", 0.5, -0.7, 0.9, 1.8, 8.0),
             JointMove("hold", 0.1, 0.1, 1.0, 2.0, 5.0)]
    plans, duration = plan_synchronized(moves)
    assert all(p.duration_s == pytest.approx(duration) for p in plans)
    for plan in plans:
        pos, vel, acc, _ = plan.sample(np.linspace(0, duration, 2001))
        assert pos[-1] == pytest.approx(plan.move.target_position, abs=1e-9)
        assert np.max(np.abs(vel)) <= plan.move.max_velocity*(1+1e-8)
        assert np.max(np.abs(acc)) <= plan.move.max_acceleration*(1+1e-8)


def test_time_stretch_preserves_limits_and_shared_duration():
    move = JointMove("slow", 0.0, 0.15, 1.0, 2.0, 10.0)
    minimum = plan_joint(move)
    stretched = plan_joint(move, minimum.duration_s*2.0)
    assert stretched.time_scale == pytest.approx(2.0)
    _, vel, acc, jerk = stretched.sample(np.linspace(0, stretched.duration_s, 5001))
    assert np.max(np.abs(vel)) <= move.max_velocity
    assert np.max(np.abs(acc)) <= move.max_acceleration
    assert np.max(np.abs(jerk)) <= move.max_jerk


@pytest.mark.parametrize("move", [
    JointMove("bad", 0, 1, 0, 1, 1),
    JointMove("bad", 0, 1, 1, -1, 1),
    JointMove("bad", 0, 1, 1, 1, math.inf),
    JointMove("", 0, 1, 1, 1, 1),
])
def test_invalid_move_is_rejected(move):
    with pytest.raises(ValueError):
        plan_joint(move)


def test_nonfinite_or_out_of_range_sample_time_is_rejected():
    plan = plan_joint(JointMove("a", 0, 1, 1, 1, 1))
    with pytest.raises(ValueError):
        plan.sample(np.array([math.nan]))
    with pytest.raises(ValueError):
        plan.sample(np.array([plan.duration_s+1]))


def test_json_cli_outputs_are_parseable_and_report_final_error(tmp_path):
    config = tmp_path/"moves.json"
    config.write_text(json.dumps({"joints": [
        {"name": "a", "start_position": 0, "target_position": 0.5,
         "max_velocity": 1, "max_acceleration": 2, "max_jerk": 10}
    ]}))
    moves = load_moves(config)
    report = write_outputs(moves, tmp_path/"out", 0.01)
    assert report["sample_count"] > 1
    assert len(list((tmp_path/"out"/"trajectory.csv").open())) == report["sample_count"]+1
    assert abs(report["joints"][0]["final_position_error"]) < 1e-10
    assert (tmp_path/"out"/"trajectory.png").read_bytes().startswith(b"\x89PNG\r\n\x1a\n")
