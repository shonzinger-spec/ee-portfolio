import pytest
from can_sim import CanFrame,Ecu,simulate_bus,encode_frame_bits


def test_classic_payload_limit():
    with pytest.raises(ValueError):CanFrame(1,b"123456789",0,"ecu")


def test_lower_id_wins_simultaneous_arbitration():
    ecus=[Ecu("low",0x80,20,lambda t:b"low"),Ecu("high",0x120,20,lambda t:b"high")]
    log=simulate_bus(ecus,10)
    assert log[0]["source"]=="low"
    assert "high" in log[0]["arbitration_losers"]
    assert log[1]["source"]=="high"


def test_extended_identifier_frame_encoding():
    bits=encode_frame_bits(CanFrame(0x1ABCDE,b"\x12\x34",0,"ecu"))
    assert bits[0]==0 and len(bits)>64 and bits[-7:]==[1]*7


def test_seedless_schedule_is_deterministic():
    ecus=[Ecu("a",0x100,10,lambda t:bytes([t%256]))]
    assert simulate_bus(ecus,30)==simulate_bus(ecus,30)


def test_error_injection_is_reported():
    ecu=Ecu("ecu",0x100,10,lambda t:b"\x01")
    log=simulate_bus([ecu],20,error_injections={("ecu",0):"bit_error"})
    assert log[0]["status"]=="error"
    assert log[0]["error"]=="bit_error"


def test_arbitration_retry_count_is_bounded():
    ecus=[Ecu("a",0x80,10,lambda t:b"a"),Ecu("b",0x120,10,lambda t:b"b")]
    log=simulate_bus(ecus,10,max_retries=2)
    retries=[row["retry_count"] for row in log if row["source"]=="b"]
    assert retries==[1]
    assert all(count<=2 for count in retries)
