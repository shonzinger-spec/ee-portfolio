import csv
import json
import math

import numpy as np
import pytest

from cncdda.io import load_config,run
from cncdda.planner import Axis,Machine,plan_path,quantize_steps


def machine()->Machine:
    return Machine((Axis("X",1,10,-100,100),Axis("Y",1,8,-100,100),Axis("Z",2,4,-100,100)),
                   max_feed_units_s=12,max_path_acceleration_units_s2=6)


def test_dda_exact_endpoints_counts_directions_and_synchronization():
    plan=plan_path(machine(),[{"X":0,"Y":0,"Z":0},{"X":7,"Y":3,"Z":-1}],feed_units_s=10)
    assert len(plan.events)==7
    assert plan.final_positions_steps=={"X":7,"Y":3,"Z":-2}
    assert sum("Y" in event.step_axes for event in plan.events)==3
    assert sum("Z" in event.step_axes for event in plan.events)==2
    assert all("Z" not in e.directions or e.directions["Z"]==-1 for e in plan.events)
    assert all(plan.events[i].time_s<plan.events[i+1].time_s for i in range(len(plan.events)-1))
    assert plan.total_duration_s==pytest.approx(plan.segments[0].duration_s)


def test_dda_line_deviation_is_bounded_by_one_step():
    plan=plan_path(machine(),[{"X":0,"Y":0,"Z":0},{"X":31,"Y":17,"Z":-4}],10)
    end=np.array([31,17,-8])
    for event in plan.events:
        pos=np.array([event.positions_steps["X"],event.positions_steps["Y"],event.positions_steps["Z"]])
        progress=event.master_tick/max(abs(end))
        error=pos-progress*end
        assert np.max(np.abs(error))<=1.0+1e-12


def test_axis_speed_caps_and_path_acceleration_are_obeyed():
    plan=plan_path(machine(),[{"X":0,"Y":0,"Z":0},{"X":10,"Y":8,"Z":-5}],feed_units_s=100)
    segment=plan.segments[0]
    assert segment.peak_feed_units_s<=12
    assert "Z" in segment.axis_speed_limits_active
    physical=np.array([10,8,-5],float);length=np.linalg.norm(physical)
    for axis in machine().axes:
        component=abs(physical["XYZ".index(axis.name)])/length
        assert segment.peak_feed_units_s*component<=axis.max_speed_units_s+1e-10
    assert segment.duration_s>0


def test_multiple_segments_reach_final_integer_positions_and_skip_zero_move():
    points=[{"X":0,"Y":0,"Z":0},{"X":0,"Y":0,"Z":0},
            {"X":4,"Y":-2,"Z":1},{"X":1,"Y":3,"Z":1}]
    plan=plan_path(machine(),points,feed_units_s=8)
    assert len(plan.segments)==3
    assert plan.segments[0].duration_s==0
    assert plan.final_positions_steps=={"X":1,"Y":3,"Z":2}
    assert plan.events[-1].positions_steps==plan.final_positions_steps
    assert plan.segments[1].duration_s+plan.segments[2].duration_s==pytest.approx(plan.total_duration_s)


@pytest.mark.parametrize("points", [
    [{"X":0,"Y":0,"Z":0}],
    [{"X":0,"Y":0},{"X":1,"Y":1}],
    [{"X":0,"Y":0,"Z":0},{"X":200,"Y":0,"Z":0}],
    [{"X":0,"Y":0,"Z":0},{"X":math.nan,"Y":1,"Z":0}],
])
def test_invalid_paths_rejected(points):
    with pytest.raises(ValueError):plan_path(machine(),points,feed_units_s=5)


def test_invalid_machine_and_limits_rejected():
    with pytest.raises(ValueError):Machine((),10,2).validate()
    with pytest.raises(ValueError):Axis("X",0,2,-1,1).validate()
    with pytest.raises(ValueError):plan_path(machine(),[{"X":0,"Y":0,"Z":0},{"X":1,"Y":1,"Z":0}],0)


def test_quantization_is_symmetric_at_half_steps_and_respects_travel_after_quantization():
    assert quantize_steps(0.5,1)==1
    assert quantize_steps(-0.5,1)==-1
    constrained=Machine((Axis("X",1,5,0.2,2),),5,4)
    with pytest.raises(ValueError,match="quantized waypoint"):
        plan_path(constrained,[{"X":0.2},{"X":1.0}],2)


def test_cli_outputs_events_summary_and_plot(tmp_path):
    path=tmp_path/"config.json"
    path.write_text(json.dumps({"machine":{"axes":[{"name":"X","steps_per_unit":10,"max_speed_units_s":5,"minimum":-5,"maximum":5},
      {"name":"Y","steps_per_unit":10,"max_speed_units_s":5,"minimum":-5,"maximum":5}],
      "max_feed_units_s":5,"max_path_acceleration_units_s2":10},
      "path":{"feed_units_s":4,"waypoints":[{"X":0,"Y":0},{"X":1,"Y":-0.5}]}}))
    m,w,f,a=load_config(path);summary=run(m,w,f,a,tmp_path/"out")
    with (tmp_path/"out"/"pulse_events.csv").open() as stream:rows=list(csv.reader(stream))
    assert len(rows)==summary["pulse_event_count"]+1
    assert len(rows[0])==8
    assert json.loads((tmp_path/"out"/"summary.json").read_text())["pulse_event_count"]>0
    assert (tmp_path/"out"/"axis_positions.png").read_bytes().startswith(b"\x89PNG\r\n\x1a\n")


def test_seeded_random_lines_preserve_counts_and_monotonic_time():
    rng=np.random.default_rng(100)
    m=machine()
    for _ in range(100):
        delta=rng.integers(-25,26,size=3)
        if not np.any(delta):continue
        end={"X":int(delta[0]),"Y":int(delta[1]),"Z":int(delta[2]/2)*2}
        p=plan_path(m,[{"X":0,"Y":0,"Z":0},end],feed_units_s=9)
        assert p.final_positions_steps=={"X":end["X"],"Y":end["Y"],"Z":end["Z"]*2}
        assert len(p.events)==max(abs(x) for x in p.final_positions_steps.values())
        assert all(a.time_s<b.time_s for a,b in zip(p.events,p.events[1:]))
