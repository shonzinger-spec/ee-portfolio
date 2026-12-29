from __future__ import annotations

from dataclasses import dataclass
import math

import numpy as np


@dataclass(frozen=True)
class Pose:
    x: float
    y: float
    z: float
    yaw: float


@dataclass(frozen=True)
class JointState:
    theta1: float
    theta2: float
    z_slide: float


@dataclass(frozen=True)
class IKSolution:
    state: JointState
    elbow: str
    singular: bool


@dataclass(frozen=True)
class Scara:
    link1_m: float = 0.35
    link2_m: float = 0.25
    base_z_m: float = 0.45
    theta1_limits_rad: tuple[float, float] = (-math.pi, math.pi)
    theta2_limits_rad: tuple[float, float] = (-math.pi, math.pi)
    slide_limits_m: tuple[float, float] = (0.0, 0.30)
    singular_tolerance: float = 1e-9

    def validate(self) -> None:
        scalars=(self.link1_m,self.link2_m,self.base_z_m,self.singular_tolerance)
        if not all(math.isfinite(v) for v in scalars):
            raise ValueError("robot dimensions and tolerances must be finite")
        if min(self.link1_m,self.link2_m) <= 0 or self.singular_tolerance <= 0:
            raise ValueError("link lengths and singularity tolerance must be positive")
        for name, bounds in (("theta1",self.theta1_limits_rad),("theta2",self.theta2_limits_rad),
                             ("slide",self.slide_limits_m)):
            if len(bounds)!=2 or not all(math.isfinite(v) for v in bounds) or bounds[0]>bounds[1]:
                raise ValueError(f"{name} limits must be finite increasing pairs")

    def forward_matrix(self, state: JointState) -> np.ndarray:
        self.validate()
        if not all(math.isfinite(v) for v in (state.theta1,state.theta2,state.z_slide)):
            raise ValueError("joint state must be finite")
        t1,t2=state.theta1,state.theta2
        c1,s1,c12,s12=math.cos(t1),math.sin(t1),math.cos(t1+t2),math.sin(t1+t2)
        # Rz(theta1) Tx(L1) Rz(theta2) Tx(L2) Tz(z_slide + base_z)
        return np.array([[c12,-s12,0,self.link1_m*c1+self.link2_m*c12],
                         [s12, c12,0,self.link1_m*s1+self.link2_m*s12],
                         [0,0,1,self.base_z_m+state.z_slide],
                         [0,0,0,1]],dtype=float)

    def forward(self, state: JointState) -> Pose:
        matrix=self.forward_matrix(state)
        return Pose(float(matrix[0,3]),float(matrix[1,3]),float(matrix[2,3]),
                    math.atan2(matrix[1,0],matrix[0,0]))

    def inverse(self, x: float, y: float, z: float, elbow: str="down",
                near_theta1: float=0.0) -> IKSolution:
        """Closed-form inverse. Of the shoulder angles that differ by whole turns and fit the
        joint limits, return the one closest to `near_theta1`."""
        self.validate()
        if not all(math.isfinite(v) for v in (x,y,z)):
            raise ValueError("Cartesian target must be finite")
        if elbow not in ("up","down"):
            raise ValueError("elbow must be 'up' or 'down'")
        radius2=x*x+y*y
        cosine=(radius2-self.link1_m**2-self.link2_m**2)/(2*self.link1_m*self.link2_m)
        tolerance=1e-12
        if cosine < -1.0-tolerance or cosine > 1.0+tolerance:
            raise ValueError("Cartesian target is outside the planar workspace")
        cosine=min(1.0,max(-1.0,cosine))
        sign=1.0 if elbow=="down" else -1.0
        sine=sign*math.sqrt(max(0.0,1.0-cosine*cosine))
        theta2=math.atan2(sine,cosine)
        raw_theta1=math.atan2(y,x)-math.atan2(self.link2_m*sine,
                                                   self.link1_m+self.link2_m*cosine)
        theta1=self._shoulder_turn(raw_theta1,near_theta1)
        slide=z-self.base_z_m
        state=JointState(theta1,theta2,slide)
        self._check_joint_limits(state)
        singular=abs(sine)<=self.singular_tolerance
        return IKSolution(state,elbow,singular)

    def _shoulder_turn(self,angle:float,near:float)->float:
        turn=2*math.pi
        lower,upper=self.theta1_limits_rad
        first=math.ceil((lower-1e-10-angle)/turn); last=math.floor((upper+1e-10-angle)/turn)
        if first>last:
            raise ValueError("IK solution violates theta1 joint limits")
        return angle+turn*min(max(round((near-angle)/turn),first),last)

    def _check_joint_limits(self,state:JointState)->None:
        values=((state.theta1,self.theta1_limits_rad,"theta1"),
                (state.theta2,self.theta2_limits_rad,"theta2"),
                (state.z_slide,self.slide_limits_m,"slide"))
        for value,(lower,upper),name in values:
            if value < lower-1e-10 or value > upper+1e-10:
                raise ValueError(f"IK solution violates {name} joint limits")
