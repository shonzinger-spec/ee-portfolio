import numpy as np
import pytest
from droop.model import Generator,LoadStep,Microgrid,simulate

def grid():
 gs=(Generator('A',5,1.5,.05,.02,.2,.3,0,12,-4,6),Generator('B',5,1.5,.10,.04,.35,.4,0,12,-4,6))
 return Microgrid(gs,10,3,inertia_mw_s_per_hz=12,damping_mw_per_hz=2,q_to_v_pu_per_mvar=.01)

def test_islanded_load_step_shares_active_power_by_droop():
 g=grid();r=simulate(g,(LoadStep(1,4,0),),8,.02);df=r['frequency_hz'][-1]-g.nominal_hz
 expected=-4/(g.damping_mw_per_hz+sum(1/x.mp_hz_per_mw for x in g.generators))
 assert df==pytest.approx(expected,abs=1e-4)
 dp=r['p_mw'][-1]-np.array([x.p_ref_mw for x in g.generators])
 assert dp.sum()==pytest.approx(4+g.damping_mw_per_hz*df,abs=1e-3) and dp[0]/dp[1]==pytest.approx(2,rel=1e-3)

def test_reactive_droop_shares_and_voltage_drops_after_q_load_step():
 g=grid();r=simulate(g,(LoadStep(1,0,2),),8,.02);dq=r['q_mvar'][-1]-np.array([x.q_ref_mvar for x in g.generators])
 assert r['voltage_pu'].min()<g.nominal_v_pu and dq[0]/dq[1]==pytest.approx(2,rel=1e-3)
 assert abs(r['voltage_pu'][-1]-g.nominal_v_pu)<.03

def test_multiple_steps_recover_and_balanced_base_stays_steady():
 g=grid();base=simulate(g,(),2,.02);assert np.max(np.abs(base['frequency_hz']-g.nominal_hz))<1e-9
 r=simulate(g,(LoadStep(1,4,2),LoadStep(5,-4,-2)),8,.02)
 assert abs(r['frequency_hz'][-1]-g.nominal_hz)<1e-3 and abs(r['voltage_pu'][-1]-g.nominal_v_pu)<1e-3

def test_unbalanced_reference_and_invalid_steps_rejected():
 with pytest.raises(ValueError,match='balance'):Microgrid(grid().generators,9,3).validate()
 with pytest.raises(ValueError,match='within'):simulate(grid(),(LoadStep(8,1,0),),8,.1)
