from __future__ import annotations

from dataclasses import dataclass
import math

import numpy as np


@dataclass(frozen=True)
class PIDConfig:
    kp:float
    ki:float
    kd:float=0.0
    output_bias:float=0.0
    output_min:float=0.0
    output_max:float=1.0
    derivative_tau_s:float=0.05

    def validate(self)->None:
        vals=(self.kp,self.ki,self.kd,self.output_bias,self.output_min,self.output_max,self.derivative_tau_s)
        if not all(math.isfinite(v) for v in vals) or self.output_min>=self.output_max or self.derivative_tau_s<0:
            raise ValueError("invalid PID configuration")


@dataclass(frozen=True)
class CascadeConfig:
    tank1_area_m2:float=0.02
    tank2_area_m2:float=0.025
    intertank_coefficient_m25_s:float=2.0e-4
    outlet_coefficient_m25_s:float=1.0e-4
    inlet_max_flow_m3_s:float=3.0e-4
    supply_head_m:float=2.0
    valve_time_constant_s:float=0.12
    max_level_m:float=1.8
    dt_s:float=0.01
    outer_period_s:float=0.20
    flow_pid:PIDConfig=PIDConfig(kp=2500.0,ki=12000.0,output_min=0.0,output_max=1.0)
    level_pid:PIDConfig=PIDConfig(kp=4.0e-4,ki=1.0e-6,kd=5.0e-4,output_bias=0.0,
                                  output_min=0.0,output_max=2.7e-4,derivative_tau_s=0.5)

    def validate(self)->None:
        vals=(self.tank1_area_m2,self.tank2_area_m2,self.intertank_coefficient_m25_s,
              self.outlet_coefficient_m25_s,self.inlet_max_flow_m3_s,self.supply_head_m,
              self.valve_time_constant_s,self.max_level_m,self.dt_s,self.outer_period_s)
        if not all(math.isfinite(v) for v in vals) or min(vals)<=0:
            raise ValueError("plant dimensions, flow coefficients, and time intervals must be finite and positive")
        if self.dt_s>self.outer_period_s:
            raise ValueError("inner integration interval must not exceed outer-loop period")
        self.flow_pid.validate(); self.level_pid.validate()


@dataclass(frozen=True)
class Scenario:
    name:str
    duration_s:float=90.0
    initial_level1_m:float=0.65
    initial_level2_m:float=0.40
    setpoint_schedule:tuple[tuple[float,float],...]=((0.0,0.50),(25.0,0.58))
    supply_head_schedule:tuple[tuple[float,float],...]=((0.0,2.0),(45.0,1.55))

    def validate(self,config:CascadeConfig)->None:
        if not self.name or not math.isfinite(self.duration_s) or self.duration_s<=0:
            raise ValueError("scenario requires a name and positive duration")
        if not (0<=self.initial_level1_m<=config.max_level_m and 0<=self.initial_level2_m<=config.max_level_m):
            raise ValueError("initial levels must be within the tank bounds")
        for label,schedule in (("setpoint",self.setpoint_schedule),("supply head",self.supply_head_schedule)):
            if not schedule or schedule[0][0]!=0 or any(not all(math.isfinite(x) for x in pair) for pair in schedule):
                raise ValueError(f"{label} schedule must start at time zero and be finite")
            if any(schedule[i][0]>=schedule[i+1][0] for i in range(len(schedule)-1)):
                raise ValueError(f"{label} schedule times must strictly increase")
        if any(not 0<=sp<=config.max_level_m for _,sp in self.setpoint_schedule):
            raise ValueError("level setpoints must stay within tank bounds")
        if any(h<=0 for _,h in self.supply_head_schedule):
            raise ValueError("supply head must remain positive")


class PID:
    def __init__(self,config:PIDConfig)->None:
        self.config=config; self.integral=0.0; self.filtered_derivative=0.0
        self.last_measurement:float|None=None

    def update(self,setpoint:float,measurement:float,dt:float,output_bias:float|None=None)->float:
        error=setpoint-measurement
        bias=self.config.output_bias if output_bias is None else output_bias
        if self.last_measurement is None or dt<=0:
            derivative=0.0
        else:
            raw=-(measurement-self.last_measurement)/dt
            alpha=1.0 if self.config.derivative_tau_s==0 else dt/(self.config.derivative_tau_s+dt)
            self.filtered_derivative+=alpha*(raw-self.filtered_derivative)
            derivative=self.filtered_derivative
        proposed=bias+self.config.kp*error+self.integral+self.config.kd*derivative
        unconstrained=proposed
        output=min(self.config.output_max,max(self.config.output_min,unconstrained))
        drives_further_high=unconstrained>self.config.output_max and error>0
        drives_further_low=unconstrained<self.config.output_min and error<0
        if not (drives_further_high or drives_further_low):
            self.integral+=self.config.ki*error*dt
        # Recompute after integration and clamp the displayed output.
        output=min(self.config.output_max,max(self.config.output_min,
                    bias+self.config.kp*error+self.integral+self.config.kd*derivative))
        self.last_measurement=measurement
        return output


def intertank_flow(level1:float,level2:float,coefficient:float)->float:
    delta=level1-level2
    if delta==0:return 0.0
    return math.copysign(coefficient*math.sqrt(abs(delta)),delta)


def inlet_flow(valve_opening:float,level1:float,supply_head:float,
               max_flow:float)->float:
    opening=min(1.0,max(0.0,valve_opening))
    head_ratio=max(0.0,(supply_head-level1)/supply_head)
    return max_flow*opening*math.sqrt(head_ratio)


def _scheduled(schedule:tuple[tuple[float,float],...],time_s:float)->float:
    value=schedule[0][1]
    for start,next_value in schedule:
        if time_s+1e-12>=start:value=next_value
        else:break
    return value


def simulate(config:CascadeConfig,scenario:Scenario)->dict[str,np.ndarray|float|str]:
    config.validate();scenario.validate(config)
    dt=config.dt_s; steps=int(math.ceil(scenario.duration_s/dt)); times=np.arange(steps+1)*dt
    times[-1]=scenario.duration_s
    level1=np.empty(steps+1);level2=np.empty(steps+1);valve=np.empty(steps+1)
    qin=np.empty(steps+1);q12=np.empty(steps+1);qout=np.empty(steps+1)
    sp_level=np.empty(steps+1);sp_flow=np.empty(steps+1);valve_cmd=np.empty(steps+1)
    level1[0]=scenario.initial_level1_m;level2[0]=scenario.initial_level2_m
    valve[0]=0.2;level_pid=PID(config.level_pid);flow_pid=PID(config.flow_pid)
    next_outer=0.0;flow_sp=0.0;cmd=valve[0]

    def flows(h1:float,h2:float,u:float,t:float)->tuple[float,float,float]:
        head=_scheduled(scenario.supply_head_schedule,t)
        return (inlet_flow(u,h1,head,config.inlet_max_flow_m3_s),
                intertank_flow(h1,h2,config.intertank_coefficient_m25_s),
                config.outlet_coefficient_m25_s*math.sqrt(max(0.0,h2)))

    def rhs(state:np.ndarray,u_command:float,t:float)->np.ndarray:
        h1,h2,u=map(float,state)
        qi,qc,qo=flows(h1,h2,u,t)
        du=(u_command-u)/config.valve_time_constant_s
        dh1=(qi-qc)/config.tank1_area_m2
        dh2=(qc-qo)/config.tank2_area_m2
        if (h1<=0 and dh1<0) or (h1>=config.max_level_m and dh1>0):dh1=0.0
        if (h2<=0 and dh2<0) or (h2>=config.max_level_m and dh2>0):dh2=0.0
        return np.array([dh1,dh2,du])

    for i,t in enumerate(times):
        head=_scheduled(scenario.supply_head_schedule,float(t))
        setpoint=_scheduled(scenario.setpoint_schedule,float(t))
        qi,qc,qo=flows(float(level1[i]),float(level2[i]),float(valve[i]),float(t))
        if t+1e-12>=next_outer:
            model_feedforward=config.outlet_coefficient_m25_s*math.sqrt(max(0.0,setpoint))
            flow_sp=level_pid.update(setpoint,float(level2[i]),config.outer_period_s,
                                     output_bias=model_feedforward)
            next_outer+=config.outer_period_s
        cmd=flow_pid.update(flow_sp,qi,dt)
        qin[i],q12[i],qout[i]=qi,qc,qo
        sp_level[i],sp_flow[i],valve_cmd[i]=setpoint,flow_sp,cmd
        if i==steps:break
        h=times[i+1]-t
        state=np.array([level1[i],level2[i],valve[i]],dtype=float)
        k1=rhs(state,cmd,t);k2=rhs(state+0.5*h*k1,cmd,t+0.5*h)
        k3=rhs(state+0.5*h*k2,cmd,t+0.5*h);k4=rhs(state+h*k3,cmd,t+h)
        new_state=state+(h/6.0)*(k1+2*k2+2*k3+k4)
        level1[i+1]=min(config.max_level_m,max(0.0,new_state[0]))
        level2[i+1]=min(config.max_level_m,max(0.0,new_state[1]))
        valve[i+1]=min(1.0,max(0.0,new_state[2]))
    return {"name":scenario.name,"time_s":times,"level1_m":level1,"level2_m":level2,
      "level_setpoint_m":sp_level,"flow_setpoint_m3_s":sp_flow,"inlet_flow_m3_s":qin,
      "intertank_flow_m3_s":q12,"outlet_flow_m3_s":qout,"valve_opening":valve,
      "valve_command":valve_cmd,"supply_head_m":np.array([_scheduled(scenario.supply_head_schedule,float(t)) for t in times]),
      "final_level_error_m":float(sp_level[-1]-level2[-1]),"max_tank_level_m":float(max(np.max(level1),np.max(level2))),
      "mass_balance_integral_m3":float(np.sum(0.5*((qin-qout)[:-1]+(qin-qout)[1:])*np.diff(times))-(
          config.tank1_area_m2*(level1[-1]-level1[0])+config.tank2_area_m2*(level2[-1]-level2[0])))}
