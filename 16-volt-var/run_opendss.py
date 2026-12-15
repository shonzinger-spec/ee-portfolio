"""Execute the included DSS feeder with an hourly Volt-VAR control loop."""
from pathlib import Path
import numpy as np
import opendssdirect as dss
from voltvar import volt_var_q_kvar,inverter_q_limit_kvar


def run():
    deck=Path(__file__).parent/"dss"/"feeder.dss"
    dss.Text.Command(f'compile "{deck}"')
    readings=[]
    for hour in range(24):
        irradiance=max(0,np.sin(np.pi*(hour-6)/12))**1.6
        dss.Text.Command(f"Edit PVSystem.PV1 irradiance={irradiance:.6f}")
        dss.Text.Command(f"Edit PVSystem.PV2 irradiance={irradiance:.6f}")
        dss.Solution.Solve()
        bus_voltage={}
        for bus_name in dss.Circuit.AllBusNames():
            dss.Circuit.SetActiveBus(bus_name)
            # puVmagAngle is a flat [Vpu, angle, Vpu, angle, ...] sequence
            # for each node on the active bus; use the first phase magnitude.
            node_voltage=dss.Bus.puVmagAngle()
            if node_voltage:
                bus_voltage[bus_name.lower()]=float(node_voltage[0])
        for pv_name,bus_name,p_kw,s_kva in (("PV1","bus3",850*irradiance,900),("PV2","bus5",750*irradiance,800)):
            voltage=bus_voltage.get(bus_name,1.0)
            q=inverter_q_limit_kvar(p_kw,s_kva,volt_var_q_kvar(voltage))
            dss.Text.Command(f"Edit PVSystem.{pv_name} kvar={q:.4f}")
        dss.Solution.Solve()
        all_voltage=[]
        for bus_name in dss.Circuit.AllBusNames():
            dss.Circuit.SetActiveBus(bus_name)
            values=dss.Bus.puVmagAngle()
            all_voltage.extend(float(values[i]) for i in range(0,len(values),2))
        readings.append((hour,min(all_voltage),max(all_voltage)))
    return readings


if __name__=="__main__":
    results=run()
    print(f"hours={len(results)} min_pu={min(x[1] for x in results):.4f} max_pu={max(x[2] for x in results):.4f}")
