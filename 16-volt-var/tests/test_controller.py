import pytest
from run_opendss import CONTROLLER,PV_SYSTEMS,run
from voltvar import VoltVarConfig,volt_var_q_kvar,inverter_q_limit_kvar


def test_low_voltage_injects_and_high_voltage_absorbs():
    assert volt_var_q_kvar(.93)>0
    assert volt_var_q_kvar(1.07)<0


def test_deadband_is_zero():
    assert volt_var_q_kvar(1.0)==0


def test_linear_droop_and_capability_circle():
    assert 0<volt_var_q_kvar(.96)<300
    q=inverter_q_limit_kvar(800,900,500)
    assert q==pytest.approx((900**2-800**2)**.5)


def test_rejects_bad_curve():
    with pytest.raises(ValueError):VoltVarConfig(v1_pu=1.0,v2_pu=.99)


@pytest.fixture(scope="module")
def controlled():
    return run(True)


@pytest.fixture(scope="module")
def uncontrolled():
    return run(False)


def test_control_narrows_the_voltage_range(controlled,uncontrolled):
    assert len(controlled)==len(uncontrolled)==24
    assert min(r.min_pu for r in uncontrolled)<.945 and max(r.max_pu for r in uncontrolled)>1.055
    assert min(r.min_pu for r in controlled)>.955 and max(r.max_pu for r in controlled)<1.045
    for on,off in zip(controlled,uncontrolled):
        # Outside the deadband, control must move the far end toward it.
        if off.end_bus_pu<.97: assert on.end_bus_pu>off.end_bus_pu
        if off.end_bus_pu>1.03: assert on.end_bus_pu<off.end_bus_pu


def test_each_hour_settles_on_the_droop_curve(controlled):
    for r in controlled:
        for (_,_,_,kva),p,q,want in zip(PV_SYSTEMS,r.p_kw,r.q_kvar,r.requested_kvar):
            assert q==pytest.approx(inverter_q_limit_kvar(p,kva,want),abs=1.0)
        assert r.requested_kvar[1]==pytest.approx(volt_var_q_kvar(r.end_bus_pu,CONTROLLER),abs=1.0)


def test_sign_and_rating_as_solved_by_opendss(controlled,uncontrolled):
    evening,noon=controlled[18],controlled[12]
    assert evening.q_kvar[1]>100 and noon.q_kvar[1]<-100
    assert all(abs(q)<1 for r in uncontrolled for q in r.q_kvar)
    for r in controlled:
        for (_,_,peak,kva),p,q in zip(PV_SYSTEMS,r.p_kw,r.q_kvar):
            assert p*p+q*q<=(kva*1.001)**2 and -1<p<=peak*1.001


def test_available_solar_power_reaches_the_feeder(controlled):
    assert controlled[7].p_kw[0]>200          # weak morning sun is not cut off
    for output in controlled[12].p_kw: assert output==pytest.approx(2200,rel=.002)


def test_noon_request_exceeds_the_remaining_capability(controlled):
    noon=controlled[12]; limit=(2220**2-2200**2)**.5
    assert noon.requested_kvar[1]<-limit-50
    assert noon.q_kvar[1]==pytest.approx(-limit,abs=2)
