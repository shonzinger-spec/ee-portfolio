import csv
import json
import math
import subprocess
import sys

import numpy as np
import pytest

from scurve.io import load_moves, write_outputs
from scurve.planner import JointMove, plan_joint, plan_synchronized


def shortest_time(d, v, a, j):
    """Exact shortest time from rest to rest, from the textbook formulas for each kind of move."""
    if v * j >= a * a:
        full_speed = v * (v / a + a / j)
        if d >= full_speed:
            return d / v + v / a + a / j
        if d >= 2 * a**3 / j**2:
            peak = (-a * a / j + math.sqrt((a * a / j)**2 + 4 * a * d)) / 2
            return 2 * (peak / a + a / j)
        return 4 * (d / 2 / j)**(1 / 3)
    full_speed = 2 * v * math.sqrt(v / j)
    return d / v + 2 * math.sqrt(v / j) if d >= full_speed else 4 * (d / 2 / j)**(1 / 3)


def check_motion(plan, steps=801):
    """Check limits, ends, and that each curve is really the slope of the one before."""
    m = plan.move
    t = np.linspace(0, plan.duration_s, steps)
    x, v, a, j = plan.sample(t)
    slack = 1 + 1e-9
    assert np.max(abs(v)) <= m.max_velocity * slack
    assert np.max(abs(a)) <= m.max_acceleration * slack
    assert np.max(abs(j)) <= m.max_jerk * slack
    size = abs(m.target_position - m.start_position)
    assert x[0] == m.start_position
    assert x[-1] == pytest.approx(m.target_position, abs=1e-9 * max(size, 1))
    assert abs(v[-1]) <= 1e-9 * m.max_velocity and abs(a[-1]) <= 1e-9 * m.max_acceleration
    dt = t[1]
    assert np.max(abs(np.diff(x) / dt - (v[1:] + v[:-1]) / 2)) <= m.max_jerk * dt**2
    assert np.max(abs(np.diff(v) / dt - (a[1:] + a[:-1]) / 2)) <= m.max_jerk * dt
    assert np.max(abs(np.diff(a) / dt)) <= np.max(abs(j)) * (1 + 1e-6)


def random_moves(count, seed):
    rng = np.random.default_rng(seed)
    for _ in range(count):
        d, v, a, j = 10 ** rng.uniform([-3, -1, -1, -1], [2, 1, 1.3, 3])
        start = rng.uniform(-5, 5)
        yield JointMove("axis", start, start + d * rng.choice((-1, 1)), v, a, j)


def test_moves_are_correct_and_as_short_as_possible():
    for move in random_moves(200, 1):
        plan = plan_joint(move)
        check_motion(plan)
        assert plan.duration_s == pytest.approx(
            shortest_time(abs(move.target_position - move.start_position), move.max_velocity, move.max_acceleration, move.max_jerk), rel=1e-9)


def test_one_move_by_hand():
    # 1 s of jerk up, 1 s down, then the same in reverse: 2 m in 4 s, top speed 1 m/s.
    x, v, a, j = plan_joint(JointMove("a", 0, 2, 5, 5, 1)).sample(np.array([0.5, 1.5, 2.0, 3.5]))
    assert x == pytest.approx([1/48, 1/6 + 0.25 + 0.125 - 1/48, 1.0, 2 - 1/48])
    assert v == pytest.approx([0.125, 0.875, 1.0, 0.125])
    assert a == pytest.approx([0.5, 0.5, 0.0, -0.5])
    assert j == pytest.approx([1, -1, -1, 1])


def test_slowed_move_keeps_its_shape():
    move = JointMove("slow", 0.2, -0.55, 1.0, 2.0, 10.0)
    fast = plan_joint(move)
    slow = plan_joint(move, 2.5 * fast.duration_s)
    check_motion(slow)
    t = np.linspace(0, fast.duration_s, 500)
    for power, (a, b) in enumerate(zip(fast.sample(t), slow.sample(2.5 * t))):
        if power < 3:
            assert b == pytest.approx(a / 2.5**power, abs=1e-9)
    assert slow.sample(np.array([0.0]))[3][0] == pytest.approx(-10 / 2.5**3)
    with pytest.raises(ValueError):
        plan_joint(move, 0.9 * fast.duration_s)


def test_joints_move_in_a_straight_line_within_every_limit():
    rng = np.random.default_rng(4)
    for _ in range(30):
        moves = [JointMove(f"j{k}", m.start_position, m.target_position, m.max_velocity, m.max_acceleration, m.max_jerk)
                 for k, m in enumerate(random_moves(3, int(rng.integers(1e6))))] + [JointMove("still", 0.3, 0.3, 1, 1, 1)]
        plans, duration = plan_synchronized(moves)
        t = np.linspace(0, duration, 200)
        progress = []
        for plan in plans:
            assert plan.duration_s == pytest.approx(duration)
            check_motion(plan)
            d = plan.move.target_position - plan.move.start_position
            if d:
                progress.append((plan.sample(t)[0] - plan.move.start_position) / d)
        assert np.max(np.ptp(progress, axis=0)) < 1e-6
        slowest = max(plan_joint(m).duration_s for m in moves)
        assert duration >= slowest * (1 - 1e-9)


def test_straight_line_is_as_fast_as_the_slowest_joint_when_one_joint_limits():
    moves = [JointMove("long", 0, 2, 1, 2, 10), JointMove("short", 0, -1, 1, 2, 10)]
    assert plan_synchronized(moves)[1] == pytest.approx(plan_joint(moves[0]).duration_s)


def test_independent_joints_finish_together_but_not_in_step():
    moves = [JointMove("soft", 0, 1, 1, 2, 10), JointMove("stiff", 0, 1, 1, 20, 1000), JointMove("still", 1, 1, 1, 1, 1)]
    plans, duration = plan_synchronized(moves, straight=False)
    assert duration == pytest.approx(max(plan_joint(m).duration_s for m in moves))
    for plan in plans:
        assert plan.duration_s == pytest.approx(duration)
        check_motion(plan)
    t = np.linspace(0, duration, 1000)
    assert np.max(abs(plans[0].sample(t)[0] - plans[1].sample(t)[0])) == pytest.approx(0.124, abs=0.002)


@pytest.mark.parametrize("straight", [True, False])
def test_exported_samples_are_equally_spaced(tmp_path, straight):
    for target in (1.2003, 1.15, 0.0371):
        moves = [JointMove("a", 0, target, 1, 2, 10), JointMove("b", 0, 0.4, 2, 3, 30)]
        write_outputs(moves, tmp_path, 0.002, straight)
        with (tmp_path / "trajectory.csv").open() as f:
            rows = [[float(x) for x in row] for row in list(csv.reader(f))[1:]]
        steps = np.diff([r[0] for r in rows])
        assert steps == pytest.approx(np.full(len(steps), 0.002), abs=1e-9)
        assert rows[-1][1] == pytest.approx(target, abs=1e-9)
        assert rows[-1][2] == pytest.approx(0, abs=1e-8)
        natural = plan_synchronized(moves, straight=straight)[1]
        assert natural - 1e-9 <= rows[-1][0] < natural + 0.002


def test_report_shows_the_real_numbers(tmp_path):
    moves = [JointMove("soft", 0, 1, 1, 2, 10), JointMove("stiff", 0, 2, 2, 40, 2000)]
    report = write_outputs(moves, tmp_path, 0.001, False)
    assert report["largest_distance_from_straight_line_percent"] == pytest.approx(12.4, abs=0.2)
    assert write_outputs(moves, tmp_path, 0.001)["largest_distance_from_straight_line_percent"] < 1e-6
    assert write_outputs([JointMove("still", 1, 1, 1, 1, 1)], tmp_path, 0.001)["sample_count"] == 1
    assert (tmp_path / "trajectory.png").read_bytes().startswith(b"\x89PNG")
    with pytest.raises(ValueError, match="too short"):
        write_outputs(moves, tmp_path, 1e-9)


def test_bad_sample_times_are_refused():
    plan = plan_joint(JointMove("a", 0, 1, 1, 1, 1))
    for bad in (math.nan, -0.001, plan.duration_s + 0.001):
        with pytest.raises(ValueError):
            plan.sample(np.array([bad]))


GOOD = {"name": "a", "start_position": 0, "target_position": 1, "max_velocity": 1, "max_acceleration": 1, "max_jerk": 1}


@pytest.mark.parametrize("change,message", [
    ({"max_velocity": 0}, "positive"), ({"max_acceleration": -1}, "positive"), ({"max_jerk": math.inf}, "finite"),
    ({"start_position": math.nan}, "finite"), ({"start_position": "0"}, "numbers"), ({"target_position": True}, "numbers"),
    ({"name": ""}, "empty"), ({"name": 3}, "text"), ({"speed": 2}, "unknown speed")])
def test_bad_joints_get_a_clear_message(tmp_path, change, message):
    path = tmp_path / "moves.json"
    path.write_text(json.dumps({"joints": [{**GOOD, **change}]}))
    with pytest.raises(ValueError, match=message):
        load_moves(path)


def test_bad_files_get_a_clear_message(tmp_path):
    path = tmp_path / "moves.json"
    for text, message in (("[]", "joints array"), ('{"joints": [1]}', "named values"), ('{"joints": [{"name": "a"}]}', "missing max_acc"),
                          (json.dumps({"joints": [GOOD, GOOD]}), "unique")):
        path.write_text(text)
        with pytest.raises(ValueError, match=message):
            load_moves(path)
    path.write_text("{")
    run = subprocess.run([sys.executable, "-m", "scurve", "--input", str(path)], capture_output=True, text=True)
    assert run.returncode == 2 and "Traceback" not in run.stderr
    with pytest.raises(ValueError):
        plan_synchronized([])
    for bad in (0, math.nan):
        with pytest.raises(ValueError, match="sample period"):
            plan_synchronized([JointMove(**GOOD)], bad)
