import json

import pytest

from sis.logic import (ADC_MAX,SensorReading,VotingConfig,VotingLogic,adc_self_test,
                       apply_stuck_bit,code_to_current,code_to_pressure,pressure_to_code)
from sis.simulation import simulate


def raw(a,b):
    return SensorReading("A",a),SensorReading("B",b)


def bar(a,b):
    return raw(pressure_to_code(a),pressure_to_code(b))


def press(logic,a,b):
    """Release the acknowledgment, then press it."""
    logic.reset(a,b,manual_ack=False)
    return logic.reset(a,b,manual_ack=True)


def running(config=None):
    logic=VotingLogic(config or VotingConfig())
    assert press(logic,*bar(100,100))
    assert not logic.trip_latched
    return logic


def test_adc_conversion_roundtrip_and_range_checks():
    assert code_to_current(pressure_to_code(0))==pytest.approx(4,abs=0.003)
    assert code_to_current(pressure_to_code(125))==pytest.approx(12,abs=0.003)
    assert code_to_current(pressure_to_code(250))==pytest.approx(20,abs=0.003)
    for pressure in range(0,251,10):
        assert code_to_pressure(pressure_to_code(pressure))==pytest.approx(pressure,abs=0.05)
    for bad in (-1,4096,10.0,True):
        with pytest.raises(ValueError): code_to_pressure(bad)
    for bad in (251,-1,float("nan")):
        with pytest.raises(ValueError): pressure_to_code(bad)


@pytest.mark.parametrize("bit",range(12))
@pytest.mark.parametrize("value",(0,1))
def test_adc_self_test_finds_the_stuck_bit(bit,value):
    assert adc_self_test(lambda code:apply_stuck_bit(code,bit,value))==[f"ADC_BIT_{bit}_STUCK_AT_{value}"]


def test_adc_self_test_passes_a_healthy_converter():
    assert adc_self_test()==[]


def test_stuck_bit_injection_changes_only_selected_code_bit():
    code=0b101010101010
    for bit in range(12):
        assert apply_stuck_bit(code,bit,0)==code&~(1<<bit)
        assert apply_stuck_bit(code,bit,1)==code|(1<<bit)


def test_powers_up_tripped_until_a_healthy_reset():
    logic=VotingLogic()
    result=logic.process(*bar(100,100))
    assert result.trip_output and not result.trip_request
    assert result.trip_reasons==("POWER_UP",)
    assert press(logic,*bar(100,100))
    assert not logic.process(*bar(100,100)).trip_output


@pytest.mark.parametrize("a,b,reason",[(181,176,"CHANNEL_A_HIGH_PRESSURE"),(176,181,"CHANNEL_B_HIGH_PRESSURE")])
def test_either_channel_alone_trips_and_latches(a,b,reason):
    logic=running()
    result=logic.process(*bar(a,b))
    assert result.channel_faults==(reason,)
    assert result.trip_request and result.trip_output
    later=logic.process(*bar(100,100))
    assert not later.trip_request and later.trip_output
    assert later.trip_reasons==(reason,)


def test_trip_threshold_is_inclusive():
    code=pressure_to_code(180)
    at=VotingConfig(trip_pressure_bar=code_to_pressure(code))
    low=pressure_to_code(176)
    assert running(at).process(*raw(code,low)).trip_output
    assert running(at).process(*raw(low,code)).trip_output
    assert not running(at).process(*raw(code-1,code-1)).trip_output


def test_reset_needs_a_new_press():
    logic=VotingLogic()
    assert not logic.reset(*bar(100,100),manual_ack=True), "held since power-up"
    assert press(logic,*bar(100,100))
    logic.process(*bar(181,181))
    for _ in range(5):
        assert not logic.reset(*bar(100,100),manual_ack=True), "held through the trip"
    assert press(logic,*bar(100,100))


def test_press_while_pressure_is_high_is_not_remembered():
    logic=running()
    logic.process(*bar(181,181))
    assert not press(logic,*bar(181,181))
    assert not logic.reset(*bar(100,100),manual_ack=True)
    assert logic.trip_latched


@pytest.mark.parametrize("a,b",[(165,155),(155,161),(160.5,160.5),(100,120),(120,100)])
def test_reset_refused_when_high_or_disagreeing(a,b):
    logic=running(VotingConfig(disagreement_limit_bar=12))
    logic.process(*bar(181,181))
    assert not press(logic,*bar(a,b))
    assert logic.trip_latched and logic.trip_reasons


@pytest.mark.parametrize("a,b",[(-1,2000),(2000,4096),(0,0),(0,2000),(2000,0),(ADC_MAX,2000)])
def test_unusable_reading_trips_and_blocks_reset(a,b):
    logic=running()
    assert logic.process(*raw(a,b)).trip_output
    assert not press(logic,*raw(a,b))
    assert logic.trip_latched


def test_both_loops_open_is_reported_on_both_channels():
    assert running().process(*raw(0,0)).channel_faults==("A:LOOP_CURRENT_LOW","B:LOOP_CURRENT_LOW")
    assert running().process(*raw(ADC_MAX,ADC_MAX)).channel_faults==("A:LOOP_CURRENT_HIGH","B:LOOP_CURRENT_HIGH")
    assert not running().process(*bar(0,0)).trip_output, "a true 0 bar is not a loop fault"


def test_disagreement_requires_configured_persistence_then_trips():
    for pair in ((100,115),(115,100)):
        logic=running()
        assert not logic.process(*bar(*pair)).trip_request
        assert not logic.process(*bar(*pair)).trip_request
        result=logic.process(*bar(*pair))
        assert result.disagreement_count==3
        assert result.channel_faults==("CHANNEL_DISAGREEMENT_PERSISTENT",)
        assert result.trip_latched


def test_intermittent_disagreement_trips():
    logic=running()
    outputs=[logic.process(*(bar(100,100) if i%3==0 else bar(100,170))).trip_output for i in range(6)]
    assert outputs==[False,False,False,False,True,True]


def test_rare_disagreement_does_not_trip():
    logic=running()
    for i in range(300):
        assert not logic.process(*(bar(100,115) if i%5==0 else bar(100,100))).trip_output


def test_reset_clears_the_disagreement_history():
    logic=running()
    for _ in range(3): logic.process(*bar(100,115))
    assert press(logic,*bar(100,100))
    assert not logic.process(*bar(100,115)).trip_output


def test_startup_adc_bit_fault_latches_trip_and_blocks_reset():
    logic=VotingLogic(startup_faults={"A":adc_self_test(lambda code:apply_stuck_bit(code,8,0)),"B":[]})
    result=logic.process(*raw(2000,2000))
    assert result.trip_request
    assert "A:ADC_BIT_8_STUCK_AT_0" in result.trip_reasons
    assert not press(logic,*raw(2000,2000))


def test_clean_self_tests_do_not_block_reset():
    logic=VotingLogic(startup_faults={"A":adc_self_test(),"B":adc_self_test()})
    assert press(logic,*bar(100,100))
    assert not logic.process(*bar(100,100)).trip_output


def test_duplicate_or_unnamed_channels_rejected():
    logic=VotingLogic()
    for names in (("A","A"),("","B"),("A","")):
        pair=[SensorReading(name,2000) for name in names]
        with pytest.raises(ValueError): logic.process(*pair)
        with pytest.raises(ValueError): logic.reset(*pair,manual_ack=True)
    assert logic.trip_latched


@pytest.mark.parametrize("bad",[
    {"trip_pressure_bar":100,"reset_pressure_bar":150},{"trip_pressure_bar":251},
    {"trip_pressure_bar":float("nan")},{"disagreement_limit_bar":0},{"disagreement_limit_bar":1e9},
    {"disagreement_samples":0},{"disagreement_samples":float("nan")},{"disagreement_samples":float("inf")},
    {"disagreement_samples":True},{"disagreement_samples":11},{"disagreement_window":10.0}])
def test_bad_configuration_rejected(bad):
    with pytest.raises(ValueError): VotingLogic(VotingConfig(**bad))


def test_example_scenarios(tmp_path):
    from sis.__main__ import __file__ as main_file
    from pathlib import Path
    summary=simulate(Path(main_file).resolve().parents[1]/"examples"/"scenarios.json",tmp_path)
    by_name={x["scenario"]:x for x in summary["scenarios"]}
    got={name:(x["first_trip_sample"],x["trip_reasons"],x["reset_samples"]) for name,x in by_name.items()}
    assert got=={
        "one_channel_high_trips_1oo2":(5,["CHANNEL_A_HIGH_PRESSURE"],[]),
        "persistent_sensor_drift_trips":(5,["CHANNEL_DISAGREEMENT_PERSISTENT"],[]),
        "adc_bit_self_test_trips":(0,["POWER_UP","A:ADC_BIT_8_STUCK_AT_0","CHANNEL_DISAGREEMENT_PERSISTENT"],[]),
        "both_loops_open_trips":(3,["A:LOOP_CURRENT_LOW","B:LOOP_CURRENT_LOW"],[]),
        "reset_needs_a_new_press_at_low_pressure":(1,[],[6])}
    for name,x in by_name.items():
        assert len((tmp_path/name/"samples.csv").read_text().splitlines())==x["sample_count"]+1
        assert (tmp_path/name/"scenario.png").read_bytes().startswith(b"\x89PNG\r\n\x1a\n")
    json.loads((tmp_path/"summary.json").read_text())
