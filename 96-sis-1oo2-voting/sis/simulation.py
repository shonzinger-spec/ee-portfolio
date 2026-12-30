from __future__ import annotations

import csv
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from .logic import (VotingConfig,VotingLogic,SensorReading,adc_self_test,
                    pressure_to_code,apply_stuck_bit)


def simulate(config_path:Path,output:Path)->dict:
    data=json.loads(config_path.read_text())
    cfg=VotingConfig(**data.get("voting",{})); cfg.validate()
    output.mkdir(parents=True,exist_ok=True)
    reports=[]
    for scenario in data["scenarios"]:
        name=scenario["name"]
        pressure=list(map(float,scenario["pressure_bar"]))
        offset_a=scenario.get("offset_a_bar",[0.0]*len(pressure))
        offset_b=scenario.get("offset_b_bar",[0.0]*len(pressure))
        if len(offset_a)!=len(pressure) or len(offset_b)!=len(pressure):
            raise ValueError(f"{name}: sensor offset arrays must match pressure samples")
        bit_fault=scenario.get("stuck_bit")
        loops_open_from=scenario.get("both_loops_open_from",len(pressure))
        ack_samples=set(scenario.get("ack_samples",[]))
        if not ack_samples<=set(range(len(pressure))):
            raise ValueError(f"{name}: acknowledgment outside the scenario")
        def convert(channel:str,code:int)->int:
            if bit_fault and bit_fault["channel"]==channel:
                return apply_stuck_bit(code,bit_fault["bit"],bit_fault["stuck_value"])
            return code
        startup={channel:adc_self_test(lambda code,channel=channel:convert(channel,code)) for channel in "AB"}
        controller=VotingLogic(cfg,startup)
        def read(i:int)->tuple[SensorReading,SensorReading]:
            if i>=loops_open_from:
                return SensorReading("A",convert("A",0)),SensorReading("B",convert("B",0))
            return tuple(SensorReading(channel,convert(channel,pressure_to_code(
                max(0.0,min(250.0,pressure[i]+float(offset[i])))))) for channel,offset in (("A",offset_a),("B",offset_b)))
        scenario_dir=output/name; scenario_dir.mkdir(parents=True,exist_ok=True)
        csv_path=scenario_dir/"samples.csv"
        first_trip=None; resets=[]
        with csv_path.open("w",newline="") as f:
            writer=csv.writer(f)
            writer.writerow(["sample","process_pressure_bar","channel_a_raw","channel_b_raw",
              "channel_a_bar","channel_b_bar","disagreement_bar","disagreement_count",
              "channel_faults","trip_request","trip_output","trip_reasons"])
            if not all(0<=p<=250 for p in pressure):
                raise ValueError(f"{name}: process pressure outside the transmitter range")
            # The logic powers up tripped. Release, then press, once before the first sample.
            controller.reset(*read(0),manual_ack=False)
            started=controller.reset(*read(0),manual_ack=True)
            for i,p in enumerate(pressure):
                a,b=read(i)
                raw_a,raw_b=a.raw_code,b.raw_code
                if controller.reset(a,b,manual_ack=i in ack_samples):
                    resets.append(i)
                result=controller.process(a,b)
                if first_trip is None and result.trip_request:
                    first_trip=i
                writer.writerow([i,f"{p:.6f}",raw_a,raw_b,
                    "" if result.pressure_a_bar is None else f"{result.pressure_a_bar:.6f}",
                    "" if result.pressure_b_bar is None else f"{result.pressure_b_bar:.6f}",
                    "" if result.disagreement_bar is None else f"{result.disagreement_bar:.6f}",
                    result.disagreement_count,"|".join(result.channel_faults),int(result.trip_request),
                    int(result.trip_output),"|".join(result.trip_reasons)])
        reports.append({"scenario":name,"sample_count":len(pressure),
          "started_after_power_up_reset":started,"first_trip_sample":first_trip,"reset_samples":resets,
          "final_trip_latched":controller.trip_latched,"trip_reasons":controller.trip_reasons,
          "stuck_bit_self_test_faults":controller.startup_faults,
          "interpretation":"synthetic logic demonstration; not a safety performance assessment"})
        fig,ax=plt.subplots(figsize=(10,5.5))
        ax.plot(range(len(pressure)),pressure,label="synthetic process pressure",color="#48d3c5")
        ax.axhline(cfg.trip_pressure_bar,color="#ff6b6b",linestyle="--",label="trip threshold")
        ax.axhline(cfg.reset_pressure_bar,color="#ffd166",linestyle=":",label="reset threshold")
        ax.set(xlabel="Sample",ylabel="Pressure (bar)",title=f"{name}: synthetic 1oo2 response")
        ax.grid(alpha=.25); ax.legend(); fig.tight_layout()
        fig.savefig(scenario_dir/"scenario.png",dpi=150); plt.close(fig)
    summary={"model":"two-channel 1oo2 trip vote with latched output and simplified diagnostics",
      "thresholds":{"trip_pressure_bar":cfg.trip_pressure_bar,"reset_pressure_bar":cfg.reset_pressure_bar,
                    "disagreement_limit_bar":cfg.disagreement_limit_bar,
                    "disagreement_samples":cfg.disagreement_samples,
                    "disagreement_window":cfg.disagreement_window},
      "scenarios":reports,
      "non_safety_notice":"educational synthetic logic only; not certified, not a safety instrumented function, and not for process control"}
    (output/"summary.json").write_text(json.dumps(summary,indent=2)+"\n")
    return summary
