import csv
import json

import numpy as np
import pytest

from interconnect.io import load_section,run,spice_subcircuit
from interconnect.solver import Conductor,CrossSection,Layer,extract


def section(er:float=3.2,grid:float=0.1)->CrossSection:
    return CrossSection(4.0,2.0,grid,(Layer(0,2.0,er),),
      (Conductor("A",1.2,1.6,0.8,1.0),Conductor("B",2.0,2.4,0.8,1.0)))


def test_capacitance_and_inductance_matrices_are_physical_and_symmetric():
    result=extract(section())
    c=result.capacitance_f_per_m;l=result.inductance_h_per_m
    assert c.shape==l.shape==(2,2)
    assert np.allclose(c,c.T,rtol=1e-12,atol=1e-24)
    assert np.allclose(l,l.T,rtol=1e-12,atol=1e-20)
    assert c[0,0]>0 and c[1,1]>0 and c[0,1]<0
    assert l[0,0]>0 and l[1,1]>0 and l[0,1]>0
    assert np.min(np.linalg.eigvalsh(c))>0
    assert np.min(np.linalg.eigvalsh(l))>0
    assert result.max_linear_residual<1e-20


def test_homogeneous_dielectric_capacitance_scales_with_er_and_inductance_does_not():
    vacuum=extract(section(er=1.0))
    dielectric=extract(section(er=4.0))
    assert dielectric.capacitance_f_per_m==pytest.approx(vacuum.capacitance_f_per_m*4.0,rel=2e-10)
    assert dielectric.inductance_h_per_m==pytest.approx(vacuum.inductance_h_per_m,rel=2e-10)


def test_grid_refinement_converges_for_capacitance_and_inductance():
    coarse=extract(section(grid=0.1));fine=extract(section(grid=0.05))
    c_error=np.linalg.norm(fine.capacitance_f_per_m-coarse.capacitance_f_per_m)/np.linalg.norm(fine.capacitance_f_per_m)
    l_error=np.linalg.norm(fine.inductance_h_per_m-coarse.inductance_h_per_m)/np.linalg.norm(fine.inductance_h_per_m)
    assert c_error<0.12
    assert l_error<0.12


def test_spice_subcircuit_has_series_coupling_and_shunt_terms():
    result=extract(section())
    net=spice_subcircuit(result,1e-3)
    assert net.startswith("* 2D-FDM-derived")
    assert ".SUBCKT INTERCONNECT P_A P_B GND" in net
    assert "L_A P_A N_A" in net and "L_B P_B N_B" in net
    assert "C_A_G N_A GND" in net and "C_A_B N_A N_B" in net
    assert "K_A_B L_A L_B" in net and net.rstrip().endswith(".ENDS INTERCONNECT")


def test_geometry_validation_rejects_gaps_overlap_and_bad_domains():
    with pytest.raises(ValueError,match="contiguous"):
        CrossSection(4,2,0.1,(Layer(0,0.9,3),Layer(1,2,4)),
                    (Conductor("A",1,1.5,0.5,0.6),)).validate()
    with pytest.raises(ValueError,match="overlap"):
        CrossSection(4,2,0.1,(Layer(0,2,3),),
          (Conductor("A",1,1.5,0.5,0.8),Conductor("B",1.4,1.8,0.6,0.9))).validate()
    with pytest.raises(ValueError,match="grid"):
        CrossSection(4,2,0.3,(Layer(0,2,3),),(Conductor("A",1,1.5,0.5,0.8),)).validate()
    with pytest.raises(ValueError,match="SPICE identifiers"):
        CrossSection(4,2,0.1,(Layer(0,2,3),),(Conductor("bad-name",1,1.5,0.5,0.8),)).validate()


def test_cli_outputs_matrices_netlist_summary_and_plot(tmp_path):
    config={"length_mm":2.0,"cross_section":{"width_um":4,"height_um":2,"grid_um":0.1,
      "layers":[{"y_min_um":0,"y_max_um":2,"relative_permittivity":3.2}],
      "conductors":[{"name":"A","x_min_um":1.2,"x_max_um":1.6,"y_min_um":0.8,"y_max_um":1.0},
        {"name":"B","x_min_um":2.0,"x_max_um":2.4,"y_min_um":0.8,"y_max_um":1.0}]}}
    path=tmp_path/"cfg.json";path.write_text(json.dumps(config))
    sec,length=load_section(path);summary=run(sec,length,tmp_path/"out")
    with (tmp_path/"out"/"capacitance_f_per_m.csv").open() as f:rows=list(csv.reader(f))
    assert len(rows)==3 and len(rows[0])==3
    assert summary["pairwise_coupling"][0]["mutual_capacitance_f_per_m"]>0
    assert "C_A_B" in (tmp_path/"out"/"interconnect.subckt.spice").read_text()
    assert json.loads((tmp_path/"out"/"summary.json").read_text())["line_length_mm"]==2.0
    assert (tmp_path/"out"/"matrices.png").read_bytes().startswith(b"\x89PNG\r\n\x1a\n")
