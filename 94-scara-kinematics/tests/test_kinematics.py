import json
import math

import numpy as np
import pytest

from scara.io import run
from scara.model import JointState, Scara
from scara.path import track_waypoints


@pytest.mark.parametrize("state,branch", [
    (JointState(0.4, 0.9, 0.12), "down"),
    (JointState(-1.1, -0.7, 0.04), "up"),
    (JointState(2.8, 1.7, 0.28), "down"),
])
def test_forward_inverse_round_trip_on_both_elbow_branches(state, branch):
    robot=Scara()
    pose=robot.forward(state)
    inverse=robot.inverse(pose.x,pose.y,pose.z,branch)
    check=robot.forward(inverse.state)
    assert check.x==pytest.approx(pose.x,abs=1e-12)
    assert check.y==pytest.approx(pose.y,abs=1e-12)
    assert check.z==pytest.approx(pose.z,abs=1e-12)
    assert inverse.elbow==branch
    assert inverse.state.theta2>0 if branch=="down" else inverse.state.theta2<0


def test_forward_matrix_homogeneous_frame_and_yaw():
    robot=Scara(0.4,0.2,0.5)
    q=JointState(math.pi/2,0.0,0.1)
    matrix=robot.forward_matrix(q)
    pose=robot.forward(q)
    assert matrix.shape==(4,4)
    assert np.allclose(matrix[3], [0,0,0,1])
    assert pose.x==pytest.approx(0,abs=1e-12)
    assert pose.y==pytest.approx(0.6,abs=1e-12)
    assert pose.z==pytest.approx(0.6)
    assert pose.yaw==pytest.approx(math.pi/2)


def test_ik_reports_singularity_and_rejects_unreachable_or_limit_violating_targets():
    robot=Scara()
    outer=robot.inverse(robot.link1_m+robot.link2_m,0.0,robot.base_z_m)
    assert outer.singular
    with pytest.raises(ValueError,match="outside"):
        robot.inverse(robot.link1_m+robot.link2_m+0.01,0.0,robot.base_z_m)
    limited=Scara(theta2_limits_rad=(-0.5,0.5))
    with pytest.raises(ValueError,match="joint limits"):
        limited.inverse(0.25,0.25,0.55,"down")
    with pytest.raises(ValueError,match="joint limits"):
        robot.inverse(0.4,0.0,0.8,"down")


def test_workspace_inner_hole_is_rejected():
    robot=Scara()
    with pytest.raises(ValueError,match="outside"):
        robot.inverse(0.02,0.0,0.55)


def test_cartesian_path_is_tracked_on_fixed_branch_with_small_fk_error():
    robot=Scara()
    points=[(0.42,0.0,0.55),(0.38,0.12,0.62),(0.28,0.18,0.50)]
    path=track_waypoints(robot,points,[1.0,1.2],0.01,"down")
    assert path.cartesian.shape==(path.joints.shape[0],3)
    assert path.time_s[0]==0
    assert path.time_s[-1]==pytest.approx(2.2)
    assert path.singular_samples==0
    for q,xyz in zip(path.joints,path.cartesian):
        pose=robot.forward(JointState(*map(float,q)))
        assert np.linalg.norm(np.array([pose.x,pose.y,pose.z])-xyz)<1e-12


def test_path_rejects_unreachable_point_and_bad_durations():
    robot=Scara()
    with pytest.raises(ValueError,match="outside"):
        track_waypoints(robot,[(0.4,0,0.55),(1.0,0,0.55)],[1.0],0.1)
    with pytest.raises(ValueError,match="durations"):
        track_waypoints(robot,[(0.4,0,0.55),(0.3,0.1,0.55)],[0.0],0.1)


def test_inverse_matches_independent_geometry():
    robot=Scara(); rng=np.random.default_rng(94)
    for t1,t2 in rng.uniform(-3.1,3.1,(500,2)):
        x=0.35*math.cos(t1)+0.25*math.cos(t1+t2); y=0.35*math.sin(t1)+0.25*math.sin(t1+t2)
        q=robot.inverse(x,y,0.55,"down" if t2>0 else "up").state
        assert math.remainder(q.theta1-t1,2*math.pi)==pytest.approx(0,abs=1e-9)
        assert q.theta2==pytest.approx(t2,abs=1e-9)


def between(robot,first,last,**kwargs):
    ends=[robot.forward(JointState(t1,0.9,0.1)) for t1 in (first,last)]
    return track_waypoints(robot,[(p.x,p.y,p.z) for p in ends],[1.0],0.01,**kwargs)


def test_shoulder_does_not_jump_a_full_turn():
    with pytest.raises(ValueError,match="pass a joint limit"):
        between(Scara(),3.0,-3.0)
    path=between(Scara(theta1_limits_rad=(-2*math.pi,2*math.pi)),3.0,-3.0)
    assert np.max(np.abs(np.diff(path.joints[:,0])))<0.02
    assert path.joints[-1,0]==pytest.approx(2*math.pi-3.0,abs=1e-9)


def test_equivalent_shoulder_angle_inside_limits_is_used():
    robot=Scara(theta1_limits_rad=(0,1.5*math.pi))
    pose=robot.forward(JointState(1.4*math.pi,0.5,0.1))
    assert robot.inverse(pose.x,pose.y,pose.z).state.theta1==pytest.approx(1.4*math.pi)
    pose=robot.forward(JointState(1.7*math.pi,0.5,0.1))
    with pytest.raises(ValueError,match="theta1 joint limits"):
        robot.inverse(pose.x,pose.y,pose.z)


@pytest.mark.parametrize("durations,period",[([0.105,0.105],0.01),([0.25,0.25],0.1),([1.0,1.0],0.01),([0.3,0.6],0.1)])
def test_every_waypoint_is_sampled(durations,period):
    points=np.array([(0.3,0.05,0.5),(0.4,0.05,0.5),(0.4,0.15,0.5)])
    path=track_waypoints(Scara(),points,durations,period)
    for point in points:
        assert np.min(np.linalg.norm(path.cartesian-point,axis=1))<1e-12
    steps=np.diff(path.time_s)
    assert steps.min()>1e-6 and steps.max()<period+1e-9


def test_near_singular_path_is_reported():
    path=track_waypoints(Scara(),[(0.5999,0,0.5),(0.45,0,0.5)],[1.0],0.001)
    assert path.singular_samples==0 and path.near_singular_samples>0
    assert path.max_joint_rates[1]>10


def test_cli_writes_tracking_csv_json_and_plots(tmp_path):
    config=tmp_path/"path.json"
    config.write_text(json.dumps({"robot":{},"path":{"waypoints":[[0.4,0,0.55],[0.35,0.1,0.6]],
        "segment_durations_s":[0.5],"elbow":"down"}}))
    report=run(config,tmp_path/"out",0.01)
    assert report["sample_count"]==51
    assert report["max_fk_ik_position_error_m"]<1e-12
    with (tmp_path/"out"/"path_tracking.csv").open() as f:
        assert sum(1 for _ in f)==report["sample_count"]+1
    for name in ("cartesian_path.png","joint_targets.png"):
        assert (tmp_path/"out"/name).read_bytes().startswith(b"\x89PNG\r\n\x1a\n")
