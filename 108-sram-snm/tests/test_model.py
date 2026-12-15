import pytest
from sram_snm.model import Cell,extract_snm,simulate,vtc

def test_hold_read_write_transients_are_finite_and_write_flips():
 c=Cell();hold=simulate(c,'hold');read=simulate(c,'read');write=simulate(c,'write')
 assert hold['final_q_v']>c.vdd_v*.8 and hold['final_qb_v']<c.vdd_v*.2
 assert read['final_q_v']>read['final_qb_v']
 assert write['write_success'] and write['final_q_v']<c.vdd_v*.2

def test_vtc_is_bounded_and_monotone_decreasing():
 x,a,b=vtc(Cell(),'hold',101)
 assert len(x)==101 and (a>=0).all() and (a<=.8).all()
 assert (a[1:]<=a[:-1]+1e-9).all()

def test_snm_extracts_bounded_hold_and_read_margins():
 c=Cell();h=extract_snm(c,'hold',101);r=extract_snm(c,'read',101)
 assert 0<=h['snm_v']<=c.vdd_v and 0<=r['snm_v']<=c.vdd_v
 assert h['snm_v']>0 and r['snm_v']<h['snm_v']

def test_invalid_voltage_and_mode_rejected():
 with pytest.raises(ValueError):Cell(vdd_v=0).validate()
 with pytest.raises(ValueError):simulate(Cell(),'invalid')

def test_snm_of_ideal_step_inverters_is_half_vdd(monkeypatch):
 import numpy as np
 from sram_snm import model
 x=np.linspace(0,1,2001);step=np.where(x<0.5,1.0,0.0)
 monkeypatch.setattr(model,'vtc',lambda c,m,p:(x,step,step))
 assert abs(model.extract_snm(Cell(vdd_v=1.0),'hold',2001)['snm_v']-0.5)<2e-3

def test_read_disturb_lowers_snm_at_every_swept_vdd():
 for v in (0.55,0.6,0.65,0.7,0.75,0.8):
  c=Cell(vdd_v=v);h=extract_snm(c,'hold')['snm_v'];r=extract_snm(c,'read')['snm_v']
  assert 0<r<0.75*h, (v,h,r)
