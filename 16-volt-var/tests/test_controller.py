import pytest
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


def test_opendss_feeder_runs_24_hour_control():
    from run_opendss import run
    results=run()
    assert len(results)==24
    assert min(row[1] for row in results)>0.90
    assert max(row[2] for row in results)<1.10
