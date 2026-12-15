from __future__ import annotations

import csv
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from .solver import Conductor,CrossSection,Layer,Extraction,extract


def load_section(path:Path)->tuple[CrossSection,float]:
    data=json.loads(path.read_text());raw=data["cross_section"]
    section=CrossSection(raw["width_um"],raw["height_um"],raw["grid_um"],
      tuple(Layer(**item) for item in raw["layers"]),
      tuple(Conductor(**item) for item in raw["conductors"]))
    return section,float(data.get("length_mm",1.0))


def _write_matrix(path:Path,names:tuple[str,...],matrix:np.ndarray,unit:str)->None:
    with path.open("w",newline="") as f:
        writer=csv.writer(f);writer.writerow(["row_conductor",*names])
        for name,row in zip(names,matrix):writer.writerow([name,*[f"{x:.12e}" for x in row]])


def spice_subcircuit(result:Extraction,length_m:float)->str:
    names=result.names;pin_names=[f"P_{name}" for name in names]
    out=["* 2D-FDM-derived one-section coupled interconnect approximation",
         "* Synthetic cross-section; no conductor resistance or frequency dispersion.",
         ".SUBCKT INTERCONNECT "+" ".join(pin_names+["GND"])]
    for name in names:out.append(f"L_{name} P_{name} N_{name} {result.inductance_h_per_m[names.index(name),names.index(name)]*length_m:.12e}")
    for i in range(len(names)):
        c_ground=float(np.sum(result.capacitance_f_per_m[i,:]))*length_m
        out.append(f"C_{names[i]}_G N_{names[i]} GND {c_ground:.12e}")
    for i in range(len(names)):
        for j in range(i+1,len(names)):
            cmut=-float(result.capacitance_f_per_m[i,j])*length_m
            out.append(f"C_{names[i]}_{names[j]} N_{names[i]} N_{names[j]} {cmut:.12e}")
    for i in range(len(names)):
        for j in range(i+1,len(names)):
            mutual=float(result.inductance_h_per_m[i,j])*length_m
            self_i=float(result.inductance_h_per_m[i,i])*length_m
            self_j=float(result.inductance_h_per_m[j,j])*length_m
            coupling=mutual/np.sqrt(self_i*self_j)
            out.append(f"K_{names[i]}_{names[j]} L_{names[i]} L_{names[j]} {coupling:.12g}")
    out.append(".ENDS INTERCONNECT")
    return "\n".join(out)+"\n"


def run(section:CrossSection,length_mm:float,output:Path)->dict:
    if not np.isfinite(length_mm) or length_mm<=0:raise ValueError("line length must be finite and positive")
    result=extract(section);length_m=length_mm*1e-3
    output.mkdir(parents=True,exist_ok=True)
    _write_matrix(output/"capacitance_f_per_m.csv",result.names,result.capacitance_f_per_m,"F/m")
    _write_matrix(output/"vacuum_capacitance_f_per_m.csv",result.names,result.vacuum_capacitance_f_per_m,"F/m")
    _write_matrix(output/"inductance_h_per_m.csv",result.names,result.inductance_h_per_m,"H/m")
    (output/"interconnect.subckt.spice").write_text(spice_subcircuit(result,length_m))
    pair_metrics=[]
    for i in range(len(result.names)):
        for j in range(i+1,len(result.names)):
            pair_metrics.append({"conductor_i":result.names[i],"conductor_j":result.names[j],
              "mutual_capacitance_f_per_m":float(-result.capacitance_f_per_m[i,j]),
              "mutual_inductance_h_per_m":float(result.inductance_h_per_m[i,j]),
              "magnetic_coupling_coefficient":float(result.inductance_h_per_m[i,j]/
                 np.sqrt(result.inductance_h_per_m[i,i]*result.inductance_h_per_m[j,j]))})
    summary={"model":"2D finite-difference quasi-static electrostatic cross-section; inductance by vacuum-capacitance duality",
      "grid_shape_nodes_y_x":list(result.grid_shape),"grid_spacing_um":section.grid_um,
      "max_linear_solve_residual":result.max_linear_residual,
      "capacitance_matrix_f_per_m":result.capacitance_f_per_m.tolist(),
      "vacuum_capacitance_matrix_f_per_m":result.vacuum_capacitance_f_per_m.tolist(),
      "inductance_matrix_h_per_m":result.inductance_h_per_m.tolist(),
      "line_length_mm":length_mm,"pairwise_coupling":pair_metrics,
      "netlist":"interconnect.subckt.spice",
      "limitations":["rectangular node-grid conductor edges are staircased and grid-dependent",
        "PEC conductors, quasi-static cross-section, nonmagnetic dielectric, no conductor resistance or frequency dispersion",
        "all domain edges represent ideal ground; no package/launch/finite-ground return details",
        "one lumped coupled section approximates the distributed line and is not a validated SPICE model"]}
    (output/"summary.json").write_text(json.dumps(summary,indent=2)+"\n")
    fig,axes=plt.subplots(1,2,figsize=(12,5))
    im=axes[0].imshow(result.capacitance_f_per_m*1e12,cmap="viridis")
    axes[0].set(xticks=range(len(result.names)),xticklabels=result.names,
                yticks=range(len(result.names)),yticklabels=result.names,title="Maxwell capacitance matrix",xlabel="Excited conductor",ylabel="Charge conductor")
    fig.colorbar(im,ax=axes[0],label="pF/m")
    im2=axes[1].imshow(result.inductance_h_per_m*1e9,cmap="magma")
    axes[1].set(xticks=range(len(result.names)),xticklabels=result.names,
                yticks=range(len(result.names)),yticklabels=result.names,title="Inductance matrix",xlabel="Current conductor",ylabel="Flux conductor")
    fig.colorbar(im2,ax=axes[1],label="nH/m")
    fig.tight_layout();fig.savefig(output/"matrices.png",dpi=160);plt.close(fig)
    return summary
