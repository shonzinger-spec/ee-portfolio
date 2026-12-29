"""Solve a synthetic feeder for 24 hours with and without Volt-VAR control."""
from dataclasses import dataclass
from pathlib import Path
import numpy as np
import opendssdirect as dss
from voltvar import VoltVarConfig,inverter_q_limit_kvar,volt_var_q_kvar

DECK=Path(__file__).resolve().parent/"dss"/"feeder.dss"
PV_SYSTEMS=(("PV1","bus3",2200.0,2220.0),("PV2","bus5",2200.0,2220.0))   # name, bus, kW peak, kVA
# Reactive range is 44 % of the inverter rating.
CONTROLLER=VoltVarConfig(q_max_kvar=0.44*2220.0)
LOAD_PROFILE=(.42,.40,.38,.37,.38,.42,.50,.55,.52,.48,.45,.44,
              .44,.45,.48,.55,.68,.85,1.0,.98,.90,.75,.60,.50)
TOLERANCE_KVAR=0.5
STEP=0.4                 # fraction of the remaining change applied per iteration
MAX_ITERATIONS=100


@dataclass(frozen=True)
class Hour:
    hour:int
    min_pu:float
    max_pu:float
    end_bus_pu:float      # bus5, the far end of the feeder
    p_kw:tuple            # delivered by PV1, PV2
    q_kvar:tuple          # delivered by PV1, PV2; positive injects
    requested_kvar:tuple  # droop-curve request before the capability limit
    iterations:int
    tap:float


def bus_voltages():
    voltages={}
    for name in dss.Circuit.AllBusNames():
        dss.Circuit.SetActiveBus(name)
        voltages[name.lower()]=dss.Bus.puVmagAngle()[::2]
    return voltages


def pv_output(name):
    """Three-phase kW and kvar delivered to the feeder, as solved by OpenDSS."""
    dss.Circuit.SetActiveElement(f"PVSystem.{name}")
    powers=dss.CktElement.Powers()
    return -sum(powers[0:6:2]),-sum(powers[1:6:2])


def solve():
    dss.Solution.Solve()
    if not dss.Solution.Converged():
        raise RuntimeError("OpenDSS power flow did not converge")


def run(control=True):
    dss.Text.Command(f'compile "{DECK}"')
    readings=[]; q=[0.0]*len(PV_SYSTEMS)
    for hour,load in enumerate(LOAD_PROFILE):
        irradiance=max(0.0,np.sin(np.pi*(hour-6)/12))**1.6
        dss.Text.Command(f"set loadmult={load}")
        for name,*_ in PV_SYSTEMS:
            dss.Text.Command(f"Edit PVSystem.{name} irradiance={irradiance:.6f}")
        requested=[0.0]*len(PV_SYSTEMS); iterations=0
        solve()
        while control:
            # Voltage depends on Q and Q depends on voltage, so step until they agree.
            voltages=bus_voltages()
            requested=[volt_var_q_kvar(float(np.mean(voltages[bus])),CONTROLLER) for _,bus,_,_ in PV_SYSTEMS]
            target=[inverter_q_limit_kvar(peak*irradiance,kva,want)     # real power comes first
                    for (_,_,peak,kva),want in zip(PV_SYSTEMS,requested)]
            if max(abs(a-b) for a,b in zip(target,q))<TOLERANCE_KVAR: break
            if iterations==MAX_ITERATIONS: raise RuntimeError(f"Volt-VAR loop did not settle at hour {hour}")
            q=[old+STEP*(new-old) for old,new in zip(q,target)]
            for (name,*_),kvar in zip(PV_SYSTEMS,q):
                dss.Text.Command(f"Edit PVSystem.{name} kvar={kvar:.4f}")
            solve(); iterations+=1
        voltages=bus_voltages()
        every=[v for values in voltages.values() for v in values]
        p_out,q_out=zip(*(pv_output(name) for name,*_ in PV_SYSTEMS))
        dss.Transformers.Name("Substation"); dss.Transformers.Wdg(2)
        readings.append(Hour(hour,min(every),max(every),float(np.mean(voltages["bus5"])),
                             p_out,q_out,tuple(requested),iterations,dss.Transformers.Tap()))
    return readings


def main():
    for label,control in (("without_control",False),("with_control",True)):
        results=run(control)
        print(f"{label} hours={len(results)} min_pu={min(r.min_pu for r in results):.4f} "
              f"max_pu={max(r.max_pu for r in results):.4f}")
    print("hour min_pu max_pu bus5_pu PV1_kW PV1_kvar PV2_kW PV2_kvar PV2_requested_kvar iterations")
    for r in results:
        print(f"{r.hour:>4} {r.min_pu:.4f} {r.max_pu:.4f} {r.end_bus_pu:.4f} {r.p_kw[0]:7.1f} {r.q_kvar[0]:7.1f} "
              f"{r.p_kw[1]:7.1f} {r.q_kvar[1]:7.1f} {r.requested_kvar[1]:7.1f} {r.iterations}")


if __name__=="__main__": main()
