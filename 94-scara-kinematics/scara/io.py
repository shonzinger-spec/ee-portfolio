from __future__ import annotations

import csv
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from .model import JointState, Scara
from .path import track_waypoints


def run(config_path:Path,output:Path,sample_period_s:float)->dict:
    config=json.loads(config_path.read_text())
    robot=Scara(**config.get("robot",{})); robot.validate()
    path_cfg=config["path"]
    path=track_waypoints(robot,path_cfg["waypoints"],path_cfg["segment_durations_s"],
                         sample_period_s,path_cfg.get("elbow","down"))
    output.mkdir(parents=True,exist_ok=True)
    with (output/"path_tracking.csv").open("w",newline="") as f:
        writer=csv.writer(f)
        writer.writerow(["time_s","x_m","y_m","z_m","theta1_rad","theta2_rad","z_slide_m",
                         "fk_x_m","fk_y_m","fk_z_m","position_error_m"])
        errors=[]
        for t,xyz,q in zip(path.time_s,path.cartesian,path.joints):
            pose=robot.forward(JointState(*map(float,q)))
            error=float(np.linalg.norm(np.array([pose.x,pose.y,pose.z])-xyz)); errors.append(error)
            writer.writerow([f"{t:.9g}",*(f"{x:.12g}" for x in xyz),*(f"{x:.12g}" for x in q),
                             f"{pose.x:.12g}",f"{pose.y:.12g}",f"{pose.z:.12g}",f"{error:.12g}"])
    summary={"model":"3-axis SCARA position kinematics; analytic inverse on a fixed elbow branch",
             "link1_m":robot.link1_m,"link2_m":robot.link2_m,"base_z_m":robot.base_z_m,
             "elbow_branch":path.elbow,"sample_count":len(path.time_s),
             "duration_s":float(path.time_s[-1]),"singular_samples":path.singular_samples,
             "near_singular_samples":path.near_singular_samples,
             "max_joint_rate_rad_or_m_per_s":path.max_joint_rates.tolist(),
             "max_fk_ik_position_error_m":max(errors),
             "max_joint_step_rad_or_m":np.max(np.abs(np.diff(path.joints,axis=0)),axis=0).tolist(),
             "limitations":["position-only tool path; yaw is determined by theta1+theta2",
               "piecewise-linear Cartesian interpolation can have velocity discontinuities at waypoints",
               "no velocity/acceleration limits, dynamics, collision checking, or control-loop model",
               "simulated kinematics only; no robot hardware validation"]}
    (output/"summary.json").write_text(json.dumps(summary,indent=2)+"\n")
    fig=plt.figure(figsize=(9,8)); ax=fig.add_subplot(111,projection="3d")
    ax.plot(path.cartesian[:,0],path.cartesian[:,1],path.cartesian[:,2],color="#32d0c6",lw=2,label="Cartesian reference")
    ax.scatter(path.cartesian[0,0],path.cartesian[0,1],path.cartesian[0,2],color="#45cf73",label="Start")
    ax.scatter(path.cartesian[-1,0],path.cartesian[-1,1],path.cartesian[-1,2],color="#ff6961",label="End")
    ax.set(xlabel="X (m)",ylabel="Y (m)",zlabel="Z (m)",title="SCARA Cartesian path (simulated)")
    ax.legend(); fig.tight_layout(); fig.savefig(output/"cartesian_path.png",dpi=150); plt.close(fig)
    fig,axes=plt.subplots(3,1,figsize=(10,8),sharex=True)
    for i,label in enumerate(("theta1 (rad)","theta2 (rad)","slide (m)")):
        axes[i].plot(path.time_s,path.joints[:,i]); axes[i].set_ylabel(label); axes[i].grid(alpha=.25)
    axes[-1].set_xlabel("Time (s)"); fig.suptitle("Analytic SCARA joint targets")
    fig.tight_layout(); fig.savefig(output/"joint_targets.png",dpi=150); plt.close(fig)
    return summary
