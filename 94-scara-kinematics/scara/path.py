from __future__ import annotations

from dataclasses import dataclass
import math

import numpy as np

from .model import Scara, JointState


@dataclass(frozen=True)
class TrackedPath:
    time_s: np.ndarray
    cartesian: np.ndarray
    joints: np.ndarray
    elbow: str
    singular_samples: int


def track_waypoints(robot:Scara, waypoints:list[tuple[float,float,float]],
                    segment_durations_s:list[float], sample_period_s:float,
                    elbow:str="down")->TrackedPath:
    """Piecewise-linear Cartesian sampling and analytic IK on one elbow branch."""
    if len(waypoints)<2 or len(segment_durations_s)!=len(waypoints)-1:
        raise ValueError("provide at least two waypoints and one duration per segment")
    if not math.isfinite(sample_period_s) or sample_period_s<=0:
        raise ValueError("sample period must be finite and positive")
    points=np.asarray(waypoints,dtype=float)
    durations=np.asarray(segment_durations_s,dtype=float)
    if points.shape!=(len(waypoints),3) or not np.all(np.isfinite(points)):
        raise ValueError("waypoints must be finite (x, y, z) triples")
    if not np.all(np.isfinite(durations)) or np.any(durations<=0):
        raise ValueError("segment durations must be finite and positive")
    bounds=np.concatenate(([0.0],np.cumsum(durations)))
    total=float(bounds[-1])
    times=np.unique(np.append(np.arange(0.0,total,sample_period_s),total))
    cart=np.empty((len(times),3)); joints=np.empty((len(times),3)); singular_count=0
    for i,t in enumerate(times):
        segment=min(int(np.searchsorted(bounds[1:],t,side="right")),len(durations)-1)
        u=min(1.0,max(0.0,(t-bounds[segment])/durations[segment]))
        xyz=points[segment]+u*(points[segment+1]-points[segment])
        solution=robot.inverse(*map(float,xyz),elbow=elbow)
        cart[i]=xyz
        joints[i]=[solution.state.theta1,solution.state.theta2,solution.state.z_slide]
        singular_count+=int(solution.singular)
    return TrackedPath(times,cart,joints,elbow,singular_count)
