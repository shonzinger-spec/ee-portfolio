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
        startup={}
        if bit_fault:
            startup[bit_fault["channel"]]=adc_self_test(bit_fault["bit"],bit_fault["stuck_value"])
        controller=VotingLogic(cfg,startup)
        scenario_dir=output/name; scenario_dir.mkdir(parents=True,exist_ok=True)
        csv_path=scenario_dir/"samples.csv"
        first_trip=None
        with csv_path.open("w",newline="") as f:
            writer=csv.writer(f)
            writer.writerow(["sample","process_pressure_bar","channel_a_raw","channel_b_raw",
              "channel_a_bar","channel_b_bar","disagreement_bar","disagreement_count",
              "channel_faults","trip_request","trip_output","trip_reasons"])
            for i,p in enumerate(pressure):
                if not 0<=p<=250:
                    raise ValueError(f"{name}: process pressure outside simulated ADC range")
                raw_a=pressure_to_code(max(0.0,min(250.0,p+float(offset_a[i]))))
                raw_b=pressure_to_code(max(0.0,min(250.0,p+float(offset_b[i]))))
                if bit_fault and bit_fault["channel"]=="A":
                    raw_a=apply_stuck_bit(raw_a,bit_fault["bit"],bit_fault["stuck_value"])
                if bit_fault and bit_fault["channel"]=="B":
                    raw_b=apply_stuck_bit(raw_b,bit_fault["bit"],bit_fault["stuck_value"])
                result=controller.process(SensorReading("A",raw_a),SensorReading("B",raw_b))
                if first_trip is None and result.trip_request:
                    first_trip=i
                writer.writerow([i,f"{p:.6f}",raw_a,raw_b,
                    "" if result.pressure_a_bar is None else f"{result.pressure_a_bar:.6f}",
                    "" if result.pressure_b_bar is None else f"{result.pressure_b_bar:.6f}",
                    "" if result.disagreement_bar is None else f"{result.disagreement_bar:.6f}",
                    result.disagreement_count,"|".join(result.channel_faults),int(result.trip_request),
                    int(result.trip_output),"|".join(result.trip_reasons)])
        reports.append({"scenario":name,"sample_count":len(pressure),
          "first_trip_sample":first_trip,
          "final_trip_latched":controller.trip_latched,"trip_reasons":controller.trip_reasons,
          "stuck_bit_self_test_faults":startup,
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
                    "disagreement_samples":cfg.disagreement_samples},
      "scenarios":reports,
      "non_safety_notice":"educational synthetic logic only; not certified, not a safety instrumented function, and not for process control"}
    (output/"summary.json").write_text(json.dumps(summary,indent=2)+"\n")
    return summary
