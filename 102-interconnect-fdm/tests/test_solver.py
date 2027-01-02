import csv
import json
import math
import re
import shutil
import subprocess
import sys
from dataclasses import replace

import numpy as np
import pytest

from interconnect.io import load_section,sensitivity,spice_subcircuit
from interconnect.solver import Conductor,CrossSection,Layer,enlarged,extract

EPS0=8.8541878128e-12


def near(value,rel=1e-6):
    """Values here are far smaller than pytest's usual absolute tolerance."""
    return pytest.approx(value,rel=rel,abs=0)


def section(er=3.2,grid=0.1,**change)->CrossSection:
    return replace(CrossSection(4.0,2.0,grid,(Layer(0,2.0,er),),
                                (Conductor("A",1.2,1.6,0.8,1.0),Conductor("B",2.0,2.4,0.8,1.0))),**change)


def plate(width,layers,grid=0.1):
    """A flat wire between grounded plates, with layers above and below it."""
    return CrossSection(width+8,2.0,grid,layers,(Conductor("P",4,4+width,0.9,1.1),))


@pytest.mark.parametrize("layers,below,above",[
    ((Layer(0,2,2.5),),2.5/0.9,2.5/0.9),
    ((Layer(0,1,2.0),Layer(1,2,5.0)),2.0/0.9,5.0/0.9),
    ((Layer(0,0.4,2.0),Layer(0.4,1.5,6.0),Layer(1.5,2,3.0)),1/(0.4/2+0.5/6),1/(0.4/6+0.5/3)),
])
def test_layers_against_the_exact_plate_formula(layers,below,above):
    # Widening the wire adds exactly plate capacitance; the edges stay the same.
    narrow,wide=(extract(plate(w,layers)).capacitance_f_per_m[0,0] for w in (4,10))
    assert (wide-narrow)/6==near(EPS0*(below+above),rel=1e-3)


def test_square_wire_in_a_square_box():
    # Exact value for a square wire half as wide as its square shield: 10.2341 times epsilon.
    def box(grid):return extract(CrossSection(2,2,grid,(Layer(0,2,1),),(Conductor("S",0.5,1.5,0.5,1.5),))).capacitance_f_per_m[0,0]/EPS0
    coarse,fine,finer=box(0.05),box(0.025),box(0.0125)
    assert finer==near(10.2341,rel=0.003)
    assert abs(finer-10.2341)<abs(fine-10.2341)<abs(coarse-10.2341)


def test_matrices_are_physical():
    r=extract(section());c=r.capacitance_f_per_m;l=r.inductance_h_per_m
    for m in (c,l):
        assert m==near(m.T,rel=1e-12)
        assert np.linalg.eigvalsh(m).min()>0
    assert c[0,1]<0<l[0,1] and c[0].sum()>0
    assert r.max_linear_residual<1e-20
    assert r.grid_shape==(21,41)


def test_wave_speed_in_one_material():
    # In a uniform material L times C equals mu times epsilon, whatever the shape.
    r=extract(section(er=4.0))
    assert r.inductance_h_per_m@r.capacitance_f_per_m==pytest.approx(4*1.25663706212e-6*EPS0*np.eye(2),rel=1e-9,abs=1e-24)
    assert r.capacitance_f_per_m==near(4*r.vacuum_capacitance_f_per_m,rel=1e-9)


def test_order_of_layers_and_mirror_image_do_not_matter():
    up=section(layers=(Layer(1.2,2,5),Layer(0,1.2,2)))
    assert extract(up).capacitance_f_per_m==near(extract(section(layers=(Layer(0,1.2,2),Layer(1.2,2,5)))).capacitance_f_per_m,rel=1e-12)
    flipped=section(layers=(Layer(0,0.8,5),Layer(0.8,2,2)),
                    conductors=(Conductor("A",1.2,1.6,1.0,1.2),Conductor("B",2.0,2.4,1.0,1.2)))
    assert extract(up).capacitance_f_per_m==near(extract(flipped).capacitance_f_per_m,rel=1e-9)


def test_resistance_by_hand():
    r=extract(section(resistivity_ohm_m=2e-8))
    assert r.resistance_ohm_per_m==near([2e-8/(0.4e-6*0.2e-6)]*2)


def values(netlist,letter):
    return {m[1]:float(m[2]) for m in re.finditer(rf"^({letter}_\S+) .* (\S+)$",netlist,re.M)}


@pytest.mark.parametrize("sections",[1,7])
def test_netlist_adds_up_to_the_whole_line(sections):
    r=extract(section());net=spice_subcircuit(r,2e-3,sections)
    assert net.splitlines()[2]==".SUBCKT INTERCONNECT NEAR_A NEAR_B FAR_A FAR_B GND"
    total=lambda letter,start:sum(v for k,v in values(net,letter).items() if k.startswith(start))
    assert total("R","R_A_")==near(r.resistance_ohm_per_m[0]*2e-3)
    assert total("L","L_B_")==near(r.inductance_h_per_m[1,1]*2e-3)
    assert total("C","C_A_G_")==near(r.capacitance_f_per_m[0].sum()*2e-3)
    assert total("C","C_A_B_")==near(-r.capacitance_f_per_m[0,1]*2e-3)
    k=r.inductance_h_per_m[0,1]/math.sqrt(r.inductance_h_per_m[0,0]*r.inductance_h_per_m[1,1])
    assert list(values(net,"K").values())==near([k]*sections)
    ends=[v for name,v in values(net,"C").items() if name in ("C_A_G_0",f"C_A_G_{sections}")]
    assert sum(ends)==near(r.capacitance_f_per_m[0].sum()*2e-3/sections)
    assert "\nR_" not in spice_subcircuit(extract(section(resistivity_ohm_m=0)),1e-3)
    with pytest.raises(ValueError):spice_subcircuit(r,1e-3,0)


@pytest.mark.skipif(not shutil.which("ngspice"),reason="ngspice is not installed")
def test_netlist_in_ngspice_behaves_like_a_resistive_wire(tmp_path):
    # Far from any reflection, a step through a long resistive wire reaches half its value after 0.38*R*C.
    one=CrossSection(4,2,0.1,(Layer(0,2,3.9),),(Conductor("A",1.8,2.2,0.8,1.0),));r=extract(one);length=5e-3
    (tmp_path/"t.cir").write_text("test\n"+spice_subcircuit(r,length,40)+"\nV1 in 0 PULSE(0 1 0 1p 1p 1)\nX1 in out 0 INTERCONNECT\n"
        ".tran 1p 4n\n.control\nrun\nmeas tran half WHEN v(out)=0.5 RISE=1\nmeas tran top MAX v(out)\n.endc\n.end\n")
    out=subprocess.run(["ngspice","-b",str(tmp_path/"t.cir")],capture_output=True,text=True).stdout
    get=lambda name:float(re.search(rf"^{name}\s*=\s*(\S+)",out,re.M)[1])
    assert get("half")==near(0.379*r.resistance_ohm_per_m[0]*length*r.capacitance_f_per_m[0,0]*length,rel=0.05)
    assert get("top")<1.01


def test_sensitivity_shows_a_box_that_is_too_small():
    s=section()
    big=enlarged(s,2)
    assert (big.width_um,big.height_um)==(8,4) and big.layers[-1].y_max_um==4
    assert big.conductors[0].x_min_um==near(3.2) and big.conductors[0].y_min_um==0.8
    rows={r["case"]:r for r in sensitivity(s)}
    c=1e12*extract(big).capacitance_f_per_m
    assert rows["grounded box 2 times larger"]["C_A_B_pf_per_m"]==near(c[0,1])
    base=1e12*extract(s).capacitance_f_per_m
    assert rows["grounded box 2 times larger"]["largest_change_percent"]==near(100*np.max(abs(c/base-1)))
    assert rows["as given"]["largest_change_percent"]==0
    fine=1e12*extract(replace(s,grid_um=0.05)).capacitance_f_per_m
    assert rows["grid twice as fine"]["C_A_A_pf_per_m"]==near(fine[0,0])


@pytest.mark.parametrize("change,message",[
    ({"layers":(Layer(0,0.9,3),Layer(1,2,4))},"contiguous"),({"layers":(Layer(0,1.5,3),)},"cover"),({"layers":(Layer(0,2,0.5),)},"er >= 1"),
    ({"layers":(Layer(0,2,math.nan),)},"finite"),({"conductors":(Conductor("A",1,1.5,0.5,0.8),Conductor("B",1.4,1.8,0.6,0.9))},"overlap"),
    ({"grid_um":0.3},"grid"),({"grid_um":math.nan},"finite"),({"conductors":(Conductor("bad-name",1,1.5,0.5,0.8),)},"SPICE identifiers"),
    ({"conductors":(Conductor("A",1,5,0.5,0.8),)},"outside"),({"resistivity_ohm_m":math.nan},"resistivity"),({"resistivity_ohm_m":-1},"resistivity")])
def test_bad_drawings_are_refused(change,message):
    with pytest.raises(ValueError,match=message):section(**change).validate()


def test_touching_metal_is_refused():
    for wires in ((Conductor("A",0,1,0.5,0.8),),(Conductor("A",1,1.5,0.5,0.8),Conductor("B",1.5,1.8,0.5,0.8))):
        with pytest.raises(ValueError,match="touch"):extract(section(conductors=wires))


def test_command_line(tmp_path):
    path=tmp_path/"cfg.json"
    config={"length_mm":2.0,"cross_section":{"width_um":4,"height_um":2,"grid_um":0.1,
      "layers":[{"y_min_um":0,"y_max_um":2,"relative_permittivity":3.2}],
      "conductors":[{"name":"A","x_min_um":1.2,"x_max_um":1.6,"y_min_um":0.8,"y_max_um":1.0},
        {"name":"B","x_min_um":2.0,"x_max_um":2.4,"y_min_um":0.8,"y_max_um":1.0}]}}
    path.write_text(json.dumps(config))
    command=[sys.executable,"-m","interconnect","--input",str(path),"--output",str(tmp_path/"out")]
    done=subprocess.run(command,check=True,capture_output=True,text=True)
    assert "WARNING: the result depends on the drawing: grounded box 2 times larger" in done.stdout
    section_read,length=load_section(path)
    assert length==2 and section_read.resistivity_ohm_m==1.72e-8
    summary=json.loads((tmp_path/"out"/"summary.json").read_text())
    r=extract(section_read)
    assert summary["resistance_exceeds_inductance_below_hz"][0]==near(r.resistance_ohm_per_m[0]/(2*math.pi*r.inductance_h_per_m[0,0]))
    with (tmp_path/"out"/"capacitance_f_per_m.csv").open() as f:rows=list(csv.reader(f))
    assert float(rows[1][2])==near(r.capacitance_f_per_m[0,1])
    netlist=(tmp_path/"out"/"interconnect.subckt.spice").read_text()
    assert sum(v for k,v in values(netlist,"R").items() if k.startswith("R_A"))==near(r.resistance_ohm_per_m[0]*2e-3)
    assert (tmp_path/"out"/"matrices.png").read_bytes().startswith(b"\x89PNG")
    path.write_text("{}")
    bad=subprocess.run(command,capture_output=True,text=True)
    assert bad.returncode==2 and "Traceback" not in bad.stderr
