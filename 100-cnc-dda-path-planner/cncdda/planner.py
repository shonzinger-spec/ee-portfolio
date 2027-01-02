from __future__ import annotations

from dataclasses import dataclass
import math

import numpy as np


@dataclass(frozen=True)
class Axis:
    name:str
    steps_per_unit:float
    max_speed_units_s:float
    minimum:float
    maximum:float

    def validate(self)->None:
        if not self.name or not all(math.isfinite(v) for v in (self.steps_per_unit,self.max_speed_units_s,self.minimum,self.maximum)):
            raise ValueError("axis name and parameters must be valid and finite")
        if self.steps_per_unit<=0 or self.max_speed_units_s<=0 or self.minimum>=self.maximum:
            raise ValueError("steps/unit and max speed must be positive; axis travel limits must increase")


@dataclass(frozen=True)
class Machine:
    axes:tuple[Axis,...]
    max_feed_units_s:float
    max_path_acceleration_units_s2:float

    def validate(self)->None:
        if not self.axes:raise ValueError("at least one machine axis is required")
        for axis in self.axes:axis.validate()
        names=[axis.name for axis in self.axes]
        if len(set(names))!=len(names):raise ValueError("axis names must be unique")
        if not math.isfinite(self.max_feed_units_s) or not math.isfinite(self.max_path_acceleration_units_s2) or min(self.max_feed_units_s,self.max_path_acceleration_units_s2)<=0:
            raise ValueError("feed and path acceleration limits must be finite and positive")


@dataclass(frozen=True)
class PulseEvent:
    time_s:float
    segment_index:int
    master_tick:int
    step_axes:tuple[str,...]
    directions:dict[str,int]
    positions_steps:dict[str,int]


@dataclass(frozen=True)
class SegmentSummary:
    index:int
    start_units:dict[str,float]
    end_units:dict[str,float]
    start_steps:dict[str,int]
    end_steps:dict[str,int]
    path_length_units:float
    duration_s:float
    peak_feed_units_s:float
    axis_speed_limits_active:tuple[str,...]
    largest_line_error_steps:float=0.0


@dataclass(frozen=True)
class Plan:
    events:tuple[PulseEvent,...]
    segments:tuple[SegmentSummary,...]
    final_positions_steps:dict[str,int]
    total_duration_s:float
    acceleration_units_s2:float=0.0


def quantize_steps(position:float,steps_per_unit:float)->int:
    """Round half steps away from zero for a predictable symmetric grid."""
    scaled=position*steps_per_unit
    return (1 if scaled>=0 else -1)*math.floor(abs(scaled)+0.5)


def _profile(distance:float,feed:float,acceleration:float)->tuple[float,float,float,float]:
    if distance<=0:return (0.0,0.0,0.0,0.0)
    t_acc=min(feed/acceleration,math.sqrt(distance/acceleration))
    peak=acceleration*t_acc
    d_acc=0.5*acceleration*t_acc*t_acc
    cruise_distance=max(0.0,distance-2*d_acc)
    t_cruise=cruise_distance/peak if peak else 0.0
    return t_acc,t_cruise,peak,2*t_acc+t_cruise


def _time_at_distance(position:float,distance:float,acceleration:float,
                      t_acc:float,t_cruise:float,peak:float,total:float)->float:
    position=min(distance,max(0.0,position))
    d_acc=0.5*acceleration*t_acc*t_acc
    if position<=d_acc:
        return math.sqrt(2.0*position/acceleration) if position else 0.0
    if position<=distance-d_acc:
        return t_acc+(position-d_acc)/peak
    return total-math.sqrt(max(0.0,2.0*(distance-position)/acceleration))


def plan_path(machine:Machine,waypoints:list[dict[str,float]],feed_units_s:float,
              path_acceleration_units_s2:float|None=None)->Plan:
    """Convert linear waypoint segments to direction/step events using integer DDA.

    Each segment starts and ends at rest. DDA emits exactly max(abs(delta_steps))
    master ticks. Each axis starts half a tick ahead, so that its pulses fall on
    either side of the ideal line and never more than half a step from it. Segment
    feed is capped so that no axis exceeds its speed limit, even where two of its
    pulses fall closer together than average. Requested feed and acceleration
    never exceed the machine limits.
    """
    machine.validate()
    if not math.isfinite(feed_units_s) or feed_units_s<=0:raise ValueError("requested feed must be finite and positive")
    accel=machine.max_path_acceleration_units_s2
    if path_acceleration_units_s2 is not None:
        if not math.isfinite(path_acceleration_units_s2) or path_acceleration_units_s2<=0:
            raise ValueError("path acceleration must be finite and positive")
        accel=min(accel,path_acceleration_units_s2)
    names=[axis.name for axis in machine.axes]
    if len(waypoints)<2:raise ValueError("at least two path waypoints are required")
    points=[]
    for point in waypoints:
        if set(point)!=set(names):raise ValueError("each waypoint must contain exactly the configured axes")
        p={name:float(point[name]) for name in names}
        if not all(math.isfinite(v) for v in p.values()):raise ValueError("waypoints must be finite")
        for axis in machine.axes:
            if not axis.minimum<=p[axis.name]<=axis.maximum:
                raise ValueError(f"waypoint violates {axis.name} travel limits")
            quantized=quantize_steps(p[axis.name],axis.steps_per_unit)/axis.steps_per_unit
            if not axis.minimum-1e-12<=quantized<=axis.maximum+1e-12:
                raise ValueError(f"quantized waypoint violates {axis.name} travel limits")
        points.append(p)
    positions={axis.name:quantize_steps(points[0][axis.name],axis.steps_per_unit) for axis in machine.axes}
    events=[];summaries=[];elapsed=0.0
    for segment_index,(start,end) in enumerate(zip(points,points[1:])):
        starts=positions.copy()
        ends={axis.name:quantize_steps(end[axis.name],axis.steps_per_unit) for axis in machine.axes}
        deltas={name:ends[name]-starts[name] for name in names}
        physical={axis.name:deltas[axis.name]/axis.steps_per_unit for axis in machine.axes}
        distance=math.sqrt(sum(value*value for value in physical.values()))
        if distance==0:
            summaries.append(SegmentSummary(segment_index,start.copy(),end.copy(),starts,ends,0.0,0.0,0.0,()))
            continue
        master=max(abs(value) for value in deltas.values())
        feed=min(feed_units_s,machine.max_feed_units_s)
        active=[]
        for axis in machine.axes:
            component=abs(physical[axis.name])
            if component:
                # Pulses lie a whole number of ticks apart. The closest pair sets the real top speed.
                steps=abs(deltas[axis.name])
                evenness=(master//steps)*steps/master if steps>1 else 1.0
                cap=axis.max_speed_units_s*distance/component*evenness
                if cap<feed:active.append(axis.name)
                feed=min(feed,cap)
        t_acc,t_cruise,peak,total=_profile(distance,feed,accel)
        accum={name:master//2 for name in names}
        worst=0
        direction={name:(1 if deltas[name]>0 else -1 if deltas[name]<0 else 0) for name in names}
        for tick in range(1,master+1):
            pulses=[]
            for name in names:
                accum[name]+=abs(deltas[name])
                if accum[name]>=master:
                    accum[name]-=master
                    positions[name]+=direction[name]
                    pulses.append(name)
            worst=max(worst,*(abs(abs(positions[name]-starts[name])*master-tick*abs(deltas[name])) for name in names))
            progress=distance*tick/master
            time=elapsed+_time_at_distance(progress,distance,accel,t_acc,t_cruise,peak,total)
            event_dirs={name:direction[name] for name in pulses}
            events.append(PulseEvent(time,segment_index,tick,tuple(pulses),event_dirs,positions.copy()))
        if positions!=ends:raise ArithmeticError("DDA pulse accumulation did not reach the quantized endpoint")
        summaries.append(SegmentSummary(segment_index,start.copy(),end.copy(),starts,ends,distance,total,peak,tuple(active),worst/master))
        elapsed+=total
    return Plan(tuple(events),tuple(summaries),positions.copy(),elapsed,accel)


def fastest_axis_speeds(plan:Plan,machine:Machine)->dict[str,float]:
    """Highest speed of each axis, from the closest two pulses in the same direction."""
    speeds={}
    for axis in machine.axes:
        last,closest=None,math.inf
        for event in plan.events:
            if axis.name in event.step_axes:
                now=(event.time_s,event.directions[axis.name])
                if last and last[1]==now[1]:closest=min(closest,now[0]-last[0])
                last=now
        speeds[axis.name]=1/(closest*axis.steps_per_unit) if closest<math.inf else 0.0
    return speeds
