import json

import pytest

from sis.logic import (ADC_MAX,SensorReading,VotingConfig,VotingLogic,adc_self_test,
                       apply_stuck_bit,code_to_pressure,pressure_to_code)
from sis.simulation import simulate


def test_adc_conversion_roundtrip_and_range_checks():
    assert pressure_to_code(125)==ADC_MAX//2+1
    assert code_to_pressure(pressure_to_code(125))==pytest.approx(125,abs=0.04)
    with pytest.raises(ValueError): code_to_pressure(4096)
    with pytest.raises(ValueError): pressure_to_code(251)


@pytest.mark.parametrize("bit,value",[(0,0),(3,1),(11,0),(8,1)])
def test_adc_self_test_detects_stuck_at_zero_and_one(bit,value):
    assert adc_self_test(bit,value)==[f"ADC_BIT_{bit}_STUCK_AT_{value}"]
    assert adc_self_test() == []


def test_stuck_bit_injection_changes_only_selected_code_bit():
    code=0b101010101010
    for bit in range(12):
        result=apply_stuck_bit(code,bit,0)
        assert ((result>>bit)&1)==0
        assert result^(code&~(1<<bit))==0


def test_1oo2_trips_when_either_channel_crosses_threshold_and_latches():
    logic=VotingLogic(VotingConfig(180,160,8,3))
    result=logic.process(SensorReading("A",pressure_to_code(181)),
                         SensorReading("B",pressure_to_code(120)))
    assert "CHANNEL_A_HIGH_PRESSURE" in result.channel_faults
    assert result.trip_request and result.trip_output and result.trip_latched
    later=logic.process(SensorReading("A",pressure_to_code(100)),
                        SensorReading("B",pressure_to_code(100)))
    assert not later.trip_request
    assert later.trip_output and later.trip_latched
    assert logic.reset(SensorReading("A",pressure_to_code(120)),
                       SensorReading("B",pressure_to_code(120)),manual_ack=False) is False
    assert logic.reset(SensorReading("A",pressure_to_code(120)),
                       SensorReading("B",pressure_to_code(120)),manual_ack=True) is True


def test_disagreement_requires_configured_persistence_then_trips():
    logic=VotingLogic(VotingConfig(180,160,8,3))
    a,b=SensorReading("A",pressure_to_code(100)),SensorReading("B",pressure_to_code(115))
    assert not logic.process(a,b).trip_request
    assert not logic.process(a,b).trip_request
    result=logic.process(a,b)
    assert result.disagreement_count==3
    assert "CHANNEL_DISAGREEMENT_PERSISTENT" in result.channel_faults
    assert result.trip_latched


def test_startup_adc_bit_fault_latches_trip_and_blocks_reset():
    faults={"A":adc_self_test(8,0)}
    logic=VotingLogic(startup_faults=faults)
    result=logic.process(SensorReading("A",1000),SensorReading("B",1000))
    assert result.trip_output
    assert any("ADC_BIT_8_STUCK_AT_0" in reason for reason in result.trip_reasons)
    assert not logic.reset(SensorReading("A",1000),SensorReading("B",1000),True)


def test_invalid_code_or_duplicate_sensor_is_fail_safe():
    logic=VotingLogic()
    result=logic.process(SensorReading("A",-1),SensorReading("B",1000))
    assert "A:ADC_CODE_INVALID" in result.channel_faults
    assert result.trip_output
    with pytest.raises(ValueError):
        logic.process(SensorReading("A",1000),SensorReading("A",1000))


def test_bad_voting_thresholds_rejected():
    with pytest.raises(ValueError): VotingConfig(100,150,8,3).validate()
    with pytest.raises(ValueError): VotingConfig(180,160,0,3).validate()


def test_synthetic_scenarios_produce_parseable_logs_and_expected_trip_classes(tmp_path):
    config={"voting":{"trip_pressure_bar":180,"reset_pressure_bar":160,
        "disagreement_limit_bar":8,"disagreement_samples":3},
      "scenarios":[
        {"name":"high","pressure_bar":[100,181]},
        {"name":"drift","pressure_bar":[100,100,100,100],"offset_b_bar":[0,10,15,18]},
        {"name":"bit","pressure_bar":[100,100],"stuck_bit":{"channel":"A","bit":3,"stuck_value":0}}]}
    path=tmp_path/"config.json"; path.write_text(json.dumps(config))
    summary=simulate(path,tmp_path/"out")
    assert [x["scenario"] for x in summary["scenarios"]]==["high","drift","bit"]
    assert all(x["final_trip_latched"] for x in summary["scenarios"])
    assert summary["scenarios"][0]["first_trip_sample"]==1
    assert summary["scenarios"][2]["first_trip_sample"]==0
    for x in summary["scenarios"]:
        folder=tmp_path/"out"/x["scenario"]
        assert len((folder/"samples.csv").read_text().splitlines())==x["sample_count"]+1
        assert (folder/"scenario.png").read_bytes().startswith(b"\x89PNG\r\n\x1a\n")
