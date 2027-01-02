from __future__ import annotations

import csv
import json
from dataclasses import replace
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from .solver import Conductor,CrossSection,Layer,Extraction,enlarged,extract


def load_section(path:Path)->tuple[CrossSection,float]:
    data=json.loads(path.read_text());raw=data["cross_section"]
    section=CrossSection(raw["width_um"],raw["height_um"],raw["grid_um"],
      tuple(Layer(**item) for item in raw["layers"]),
      tuple(Conductor(**item) for item in raw["conductors"]),
      data.get("resistivity_ohm_m",1.72e-8))
    return section,float(data.get("length_mm",1.0))


def _write_matrix(path:Path,names:tuple[str,...],matrix:np.ndarray,unit:str)->None:
    with path.open("w",newline="") as f:
        writer=csv.writer(f);writer.writerow(["row_conductor",*names])
        for name,row in zip(names,matrix):writer.writerow([name,*[f"{x:.12e}" for x in row]])


def spice_subcircuit(result:Extraction,length_m:float,sections:int=10)->str:
    """The line as a chain of equal sections, each with its resistance, inductance and capacitance.

    Half of a section's capacitance sits at each end. Pins: every near end, then every far end, then ground.
    """
    if sections<1:raise ValueError("at least one section is required")
    names=result.names;n=len(names);step=length_m/sections
    resistance=np.zeros(n) if result.resistance_ohm_per_m is None else result.resistance_ohm_per_m
    def node(i:int,k:int)->str:
        return f"NEAR_{names[i]}" if k==0 else f"FAR_{names[i]}" if k==sections else f"{names[i]}_{k}"
    out=[f"* Coupled wires from a 2D field solution: {sections} sections, {length_m*1e3:g} mm",
         "* Resistance is the DC value. No skin effect or dielectric loss.",
         ".SUBCKT INTERCONNECT "+" ".join([*(node(i,0) for i in range(n)),*(node(i,sections) for i in range(n)),"GND"])]
    self_l=np.diag(result.inductance_h_per_m)*step
    for k in range(sections):
        for i in range(n):
            start=node(i,k)
            if resistance[i]>0:
                out.append(f"R_{names[i]}_{k} {start} {names[i]}_{k}R {resistance[i]*step:.12e}");start=f"{names[i]}_{k}R"
            out.append(f"L_{names[i]}_{k} {start} {node(i,k+1)} {self_l[i]:.12e}")
        for i in range(n):
            for j in range(i+1,n):
                coupling=result.inductance_h_per_m[i,j]*step/np.sqrt(self_l[i]*self_l[j])
                out.append(f"K_{names[i]}_{names[j]}_{k} L_{names[i]}_{k} L_{names[j]}_{k} {coupling:.12g}")
    for k in range(sections+1):
        share=step*(0.5 if k in (0,sections) else 1.0)
        for i in range(n):
            out.append(f"C_{names[i]}_G_{k} {node(i,k)} GND {float(np.sum(result.capacitance_f_per_m[i,:]))*share:.12e}")
            for j in range(i+1,n):
                out.append(f"C_{names[i]}_{names[j]}_{k} {node(i,k)} {node(j,k)} {-float(result.capacitance_f_per_m[i,j])*share:.12e}")
    out.append(".ENDS INTERCONNECT")
    return "\n".join(out)+"\n"


def sensitivity(section:CrossSection)->list[dict]:
    """The same wires with a finer or coarser grid, and with the grounded box further away."""
    rows=[]
    cases=[("as given",section)]
    for name,factor in (("grid twice as fine",0.5),):
        cases.append((name,replace(section,grid_um=section.grid_um*factor)))
    for factor in (1.5,2.0):
        cases.append((f"grounded box {factor:g} times larger",enlarged(section,factor)))
    base=None
    for name,item in cases:
        c=extract(item).capacitance_f_per_m
        base=c if base is None else base
        rows.append({"case":name,"largest_change_percent":float(100*np.max(np.abs(c-base)/np.abs(base))),
                     **{f"C_{a}_{b}_pf_per_m":float(1e12*c[i,j]) for i,a in enumerate(x.name for x in item.conductors)
                        for j,b in enumerate(x.name for x in item.conductors) if j>=i}})
    return rows


def run(section:CrossSection,length_mm:float,output:Path)->dict:
    if not np.isfinite(length_mm) or length_mm<=0:raise ValueError("line length must be finite and positive")
    result=extract(section);length_m=length_mm*1e-3
    output.mkdir(parents=True,exist_ok=True)
    _write_matrix(output/"capacitance_f_per_m.csv",result.names,result.capacitance_f_per_m,"F/m")
    _write_matrix(output/"vacuum_capacitance_f_per_m.csv",result.names,result.vacuum_capacitance_f_per_m,"F/m")
    _write_matrix(output/"inductance_h_per_m.csv",result.names,result.inductance_h_per_m,"H/m")
    with (output/"resistance_ohm_per_m.csv").open("w",newline="") as f:
        writer=csv.writer(f);writer.writerow(["conductor","resistance_ohm_per_m"])
        for name,value in zip(result.names,result.resistance_ohm_per_m):writer.writerow([name,f"{value:.9g}"])
    rows=sensitivity(section)
    with (output/"sensitivity.csv").open("w",newline="") as f:
        writer=csv.writer(f);writer.writerow(rows[0])
        for row in rows:writer.writerow([f"{v:.4f}" if isinstance(v,float) else v for v in row.values()])
    warnings=[f"the result depends on the drawing: {row['case']} changes a capacitance by {row['largest_change_percent']:.1f}%"
              for row in rows if row["largest_change_percent"]>5]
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
      "resistance_ohm_per_m":result.resistance_ohm_per_m.tolist(),
      "resistance_exceeds_inductance_below_hz":(result.resistance_ohm_per_m/(2*np.pi*np.diag(result.inductance_h_per_m))).tolist(),
      "sensitivity":rows,"warnings":warnings,
      "line_length_mm":length_mm,"pairwise_coupling":pair_metrics,
      "netlist":"interconnect.subckt.spice",
      "limitations":["rectangular node-grid conductor edges are staircased and grid-dependent",
        "field solved for perfect conductors, quasi-static cross-section, nonmagnetic dielectric, DC resistance only, no frequency dispersion",
        "all domain edges represent ideal ground; no package/launch/finite-ground return details",
        "the netlist is a chain of ten lumped sections, valid while each is short compared with a wavelength"]}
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
