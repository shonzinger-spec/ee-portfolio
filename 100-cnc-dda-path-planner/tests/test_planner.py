import csv
import json
import math
import subprocess
import sys
from itertools import pairwise

import numpy as np
import pytest

from cncdda.planner import Axis,Machine,fastest_axis_speeds,plan_path,quantize_steps


def machine(x=10.0,y=8.0,z=4.0,feed=12.0,accel=6.0)->Machine:
    return Machine((Axis("X",1,x,-100,100),Axis("Y",1,y,-100,100),Axis("Z",2,z,-100,100)),feed,accel)


def at(x,y=0,z=0):return {"X":x,"Y":y,"Z":z}


def random_plans(count,seed):
    rng=np.random.default_rng(seed)
    for _ in range(count):
        steps=rng.choice((1.0,7.3,80.0),3)
        m=Machine(tuple(Axis(n,s,v,-60,60) for n,s,v in zip("XYZ",steps,rng.uniform(1,40,3))),rng.uniform(5,60),rng.uniform(5,300))
        points=[dict(zip("XYZ",rng.uniform(-8,8,3))) for _ in range(rng.integers(2,5))]
        yield m,points,plan_path(m,points,rng.uniform(1,80),rng.uniform(1,500))


def test_every_axis_arrives_with_the_right_number_of_steps():
    for m,points,plan in random_plans(60,1):
        place={a.name:quantize_steps(points[0][a.name],a.steps_per_unit) for a in m.axes}
        for segment,(event_set) in enumerate([[e for e in plan.events if e.segment_index==k] for k in range(len(points)-1)]):
            for event in event_set:
                for name in event.step_axes:place[name]+=event.directions[name]
                assert event.positions_steps==place
            assert place=={a.name:quantize_steps(points[segment+1][a.name],a.steps_per_unit) for a in m.axes}
            assert len(event_set)==max(abs(plan.segments[segment].end_steps[n]-plan.segments[segment].start_steps[n]) for n in "XYZ")
        assert plan.final_positions_steps==place


def test_steps_stay_within_half_a_step_of_the_line():
    for m,points,plan in random_plans(60,2):
        for s in plan.segments:
            start=np.array([s.start_steps[n] for n in "XYZ"]);move=np.array([s.end_steps[n] for n in "XYZ"])-start
            events=[e for e in plan.events if e.segment_index==s.index]
            errors=[abs(np.array([e.positions_steps[n] for n in "XYZ"])-start-move*e.master_tick/len(events)).max() for e in events]
            assert max(errors)<=0.5+1e-12
            assert s.largest_line_error_steps==pytest.approx(max(errors),abs=1e-9)


def test_no_axis_is_ever_too_fast():
    for m,points,plan in random_plans(60,3):
        for axis in m.axes:
            pulses=[(e.time_s,e.directions[axis.name]) for e in plan.events if axis.name in e.step_axes]
            speeds=[1/(b[0]-a[0])/axis.steps_per_unit for a,b in pairwise(pulses) if a[1]==b[1]]
            assert max(speeds,default=0)<=axis.max_speed_units_s*(1+1e-9)
            assert fastest_axis_speeds(plan,m)[axis.name]==pytest.approx(max(speeds,default=0))


def test_uneven_pulses_lower_the_feed():
    m=Machine((Axis("X",100,1000,-500,500),Axis("Y",100,10,-500,500)),1000,1000)
    plan=plan_path(m,[{"X":0,"Y":0},{"X":60,"Y":40}],1000)
    assert fastest_axis_speeds(plan,m)["Y"]==pytest.approx(10)
    assert plan.segments[0].axis_speed_limits_active==("X","Y") or plan.segments[0].axis_speed_limits_active==("Y",)
    even=plan_path(m,[{"X":0,"Y":0},{"X":80,"Y":40}],1000)
    assert even.segments[0].peak_feed_units_s*40/math.hypot(80,40)==pytest.approx(10)


def position_on_path(t,length,feed,accel):
    """Distance travelled, by adding up speed in small steps."""
    times=np.linspace(0,t,20001);ramp=min(feed/accel,math.sqrt(length/accel))
    total=length/(accel*ramp)+ramp
    speed=np.minimum(np.minimum(accel*times,accel*(total-times)),accel*ramp)
    return np.trapezoid(speed,times)


@pytest.mark.parametrize("length,feed",[(40,9.0),(5,9.0),(1,0.5)])
def test_pulse_times_follow_the_speed_profile(length,feed):
    m=Machine((Axis("X",10,100,-500,500),),50,6)
    plan=plan_path(m,[{"X":0},{"X":length}],feed)
    for event in plan.events[::max(1,len(plan.events)//12)]:
        assert position_on_path(event.time_s,length,feed,6)==pytest.approx(event.master_tick/10,abs=1e-3)
    peak=min(feed,math.sqrt(length*6))
    assert plan.segments[0].peak_feed_units_s==pytest.approx(peak)
    assert plan.total_duration_s==pytest.approx(length/peak+peak/6)
    assert plan.events[-1].time_s==pytest.approx(plan.total_duration_s)


def test_machine_limits_always_win():
    m=machine(100,100,100)
    fast=plan_path(m,[at(0),at(50)],1000,5000)
    assert fast.acceleration_units_s2==6
    assert fast.total_duration_s==pytest.approx(50/12+12/6)
    assert plan_path(m,[at(0),at(50)],1000).total_duration_s==fast.total_duration_s
    gentle=plan_path(m,[at(0),at(50)],1000,3)
    assert gentle.acceleration_units_s2==3
    assert gentle.total_duration_s==pytest.approx(50/12+12/3)


def test_segments_follow_each_other_and_rest_between():
    plan=plan_path(machine(),[at(0),at(0),at(4,-2,1),at(1,3,1)],8)
    assert [s.duration_s>0 for s in plan.segments]==[False,True,True]
    first=[e.time_s for e in plan.events if e.segment_index==1];second=[e.time_s for e in plan.events if e.segment_index==2]
    assert first[-1]==pytest.approx(plan.segments[1].duration_s)
    assert second[-1]-first[-1]==pytest.approx(plan.segments[2].duration_s)
    assert all(a.time_s<b.time_s for a,b in pairwise(plan.events))


def test_rounding_to_steps():
    assert [quantize_steps(v,1) for v in (0.5,-0.5,1.49,-2.5)]==[1,-1,1,-3]
    tight=Machine((Axis("X",1,5,0.2,2),),5,4)
    with pytest.raises(ValueError,match="quantized waypoint"):
        plan_path(tight,[{"X":0.2},{"X":1.0}],2)
    with pytest.raises(ValueError,match="waypoint violates X"):
        plan_path(tight,[{"X":1.0},{"X":2.3}],2)


@pytest.mark.parametrize("points",[[at(0)],[{"X":0,"Y":0},{"X":1,"Y":1}],[at(0),at(200)],[at(0),at(math.nan)]])
def test_bad_paths_are_refused(points):
    with pytest.raises(ValueError):plan_path(machine(),points,5)


def test_bad_machines_are_refused():
    with pytest.raises(ValueError):Machine((),10,2).validate()
    with pytest.raises(ValueError):Axis("X",0,2,-1,1).validate()
    with pytest.raises(ValueError):machine(feed=math.nan).validate()
    for feed,accel in ((0,None),(math.nan,None),(5,0),(5,math.nan),(5,-1)):
        with pytest.raises(ValueError,match="finite and positive"):plan_path(machine(),[at(0),at(1)],feed,accel)


def test_command_line(tmp_path):
    path=tmp_path/"config.json"
    axes=[{"name":n,"steps_per_unit":10,"max_speed_units_s":5,"minimum":-5,"maximum":5} for n in "XY"]
    config={"machine":{"axes":axes,"max_feed_units_s":5,"max_path_acceleration_units_s2":10},
            "path":{"feed_units_s":40,"path_acceleration_units_s2":5000,"waypoints":[{"X":0.05,"Y":0},{"X":1,"Y":-0.5}]}}
    path.write_text(json.dumps(config))
    command=[sys.executable,"-m","cncdda","--input",str(path),"--output",str(tmp_path/"out")]
    done=subprocess.run(command,check=True,capture_output=True,text=True)
    assert "requested feed 40 was reduced" in done.stdout and "requested acceleration 5000 was reduced" in done.stdout
    summary=json.loads((tmp_path/"out"/"summary.json").read_text())
    assert all(summary["fastest_axis_speed_units_s"][n]<=5*(1+1e-9) for n in "XY")
    with (tmp_path/"out"/"pulse_events.csv").open() as stream:rows=list(csv.reader(stream))
    assert len(rows)==summary["pulse_event_count"]+1==10 and len(rows[0])==8
    assert (tmp_path/"out"/"axis_positions.png").read_bytes().startswith(b"\x89PNG")
    del config["path"]["feed_units_s"];path.write_text(json.dumps(config))
    bad=subprocess.run(command,capture_output=True,text=True)
    assert bad.returncode==2 and "Traceback" not in bad.stderr
