from __future__ import annotations

import csv
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from .planner import Axis,Machine,plan_path


def load_config(path:Path)->tuple[Machine,list[dict[str,float]],float,float|None]:
    data=json.loads(path.read_text());raw=data["machine"]
    machine=Machine(tuple(Axis(**axis) for axis in raw["axes"]),
                    raw["max_feed_units_s"],raw["max_path_acceleration_units_s2"])
    path_data=data["path"]
    return machine,path_data["waypoints"],path_data["feed_units_s"],path_data.get("path_acceleration_units_s2")


def run(machine:Machine,waypoints:list[dict[str,float]],feed_units_s:float,
        path_acceleration_units_s2:float|None,output:Path)->dict:
    plan=plan_path(machine,waypoints,feed_units_s,path_acceleration_units_s2)
    output.mkdir(parents=True,exist_ok=True)
    axis_names=[axis.name for axis in machine.axes]
    with (output/"pulse_events.csv").open("w",newline="") as f:
        writer=csv.writer(f)
        writer.writerow(["time_s","segment_index","master_tick","step_axes",
                         *[f"{name}_direction" for name in axis_names],
                         *[f"{name}_position_steps" for name in axis_names]])
        for event in plan.events:
            writer.writerow([f"{event.time_s:.12g}",event.segment_index,event.master_tick,
              ";".join(event.step_axes),*[event.directions.get(name,0) for name in axis_names],
              *[event.positions_steps[name] for name in axis_names]])
    final_units={axis.name:plan.final_positions_steps[axis.name]/axis.steps_per_unit for axis in machine.axes}
    quantization_error={axis.name:final_units[axis.name]-waypoints[-1][axis.name] for axis in machine.axes}
    summaries=[{"segment_index":s.index,"start_steps":s.start_steps,"end_steps":s.end_steps,
      "path_length_units":s.path_length_units,"duration_s":s.duration_s,
      "peak_feed_units_s":s.peak_feed_units_s,
      "axis_speed_caps_active":list(s.axis_speed_limits_active)} for s in plan.segments]
    summary={"model":"integer multi-axis DDA pulse interpolation with per-segment rest-to-rest trapezoidal/triangular path speed",
      "axis_names":axis_names,"pulse_event_count":len(plan.events),"total_duration_s":plan.total_duration_s,
      "final_positions_steps":plan.final_positions_steps,"final_positions_units":final_units,
      "quantization_error_units":quantization_error,"segments":summaries,
      "assumptions":["waypoints are linearly interpolated and rounded to nearest axis step",
        "each segment starts and ends at zero path speed; no corner blending",
        "pulse events are ideal timestamps; electrical pulse width, setup/hold, and controller latency are not modeled",
        "per-axis speed caps are enforced from quantized segment direction ratios; no torque, jerk, following error, or machine dynamics"]}
    (output/"summary.json").write_text(json.dumps(summary,indent=2)+"\n")
    fig,ax=plt.subplots(figsize=(11,6))
    if plan.events:
        times=[0.0]+[event.time_s for event in plan.events]
        for axis in machine.axes:
            values=[round(waypoints[0][axis.name]*axis.steps_per_unit)]
            values.extend(event.positions_steps[axis.name] for event in plan.events)
            ax.step(times,values,where="post",label=axis.name)
    ax.set(xlabel="Time (s)",ylabel="Commanded position (steps)",title="Time-synchronized DDA axis positions (simulation)")
    ax.grid(alpha=.25);ax.legend();fig.tight_layout();fig.savefig(output/"axis_positions.png",dpi=150);plt.close(fig)
    return summary
