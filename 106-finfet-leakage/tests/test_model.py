import pytest

from finfet_leakage.model import FinFET, leakage_components, sweep


def test_leakage_components_are_finite_nonnegative_and_sum():
    result=leakage_components(FinFET())
    components=result["subthreshold_a"]+result["source_drain_tunneling_a"]+result["gate_direct_tunneling_a"]
    assert all(value>=0 for value in result.values())
    assert result["total_leakage_a"]==pytest.approx(components,rel=1e-14)
    assert result["static_power_w"]==pytest.approx(0.7*components,rel=1e-14)
    assert 0<result["sd_wkb_transmission"]<=1
    assert 0<result["gate_wkb_transmission"]<=1


def test_subthreshold_current_increases_with_temperature():
    cold=leakage_components(FinFET(temperature_k=250))
    hot=leakage_components(FinFET(temperature_k=400))
    assert hot["subthreshold_a"]>cold["subthreshold_a"]


def test_source_drain_tunnel_transmission_increases_as_channel_shortens():
    long=leakage_components(FinFET(channel_length_nm=9))
    short=leakage_components(FinFET(channel_length_nm=4))
    assert short["sd_wkb_transmission"]>long["sd_wkb_transmission"]
    assert short["source_drain_tunneling_a"]>long["source_drain_tunneling_a"]


def test_gate_direct_tunneling_responds_to_oxide_thickness_and_dielectric():
    thin=leakage_components(FinFET(gate_oxide_thickness_nm=1.0))
    thick=leakage_components(FinFET(gate_oxide_thickness_nm=2.0))
    lower_k=leakage_components(FinFET(gate_oxide_k=10.0))
    higher_k=leakage_components(FinFET(gate_oxide_k=30.0))
    assert thin["gate_wkb_transmission"]>thick["gate_wkb_transmission"]
    assert lower_k["gate_wkb_transmission"]>higher_k["gate_wkb_transmission"]


def test_sweep_has_full_length_temperature_grid_and_rejects_non_sub10nm():
    rows=sweep([4,7,9],[250,300],FinFET())
    assert len(rows)==6
    with pytest.raises(ValueError,match="sub-10-nm"):
        leakage_components(FinFET(channel_length_nm=10))
