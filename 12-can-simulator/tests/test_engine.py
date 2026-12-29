import pytest
from can_sim import CanFrame,Ecu,simulate_bus,encode_frame_bits


def destuff(bits):
    """Independent receiver: remove stuff bits and fail on six equal bits in a row."""
    out=[]; run=0; last=None; skip=False
    for bit in bits:
        if skip:
            assert bit!=last,"stuff error"
            last=bit; run=1; skip=False
            continue
        run=run+1 if bit==last else 1
        last=bit; out.append(bit); skip=run==5
    return out


def number(bits):
    return int("".join(map(str,bits)),2)


def test_classic_payload_limit():
    with pytest.raises(ValueError):CanFrame(1,b"123456789",0,"ecu")


def test_identifier_limits():
    with pytest.raises(ValueError):CanFrame(0x20000000,b"",0,"ecu")
    with pytest.raises(ValueError):CanFrame(0x800,b"",0,"ecu",extended=False)


@pytest.mark.parametrize("payload",[b"",b"\x00"*8,b"\xff"*8,b"\x12\x34",bytes(range(5))])
@pytest.mark.parametrize("identifier,extended",[(0,False),(0x120,False),(0x7FF,False),
                                                (0,True),(0x1ABCDE,True),(0x1FFFFFFF,True)])
def test_frame_fields_and_length(identifier,extended,payload):
    wire=encode_frame_bits(CanFrame(identifier,payload,0,"ecu",extended))
    assert wire[-10:]==[1]*10                       # CRC delimiter, ACK slot, ACK delimiter, EOF
    bits=destuff(wire[:-10])
    # Data frames have 44 (standard) or 64 (extended) bits plus the payload, before stuffing.
    assert len(bits)+10==(64 if extended else 44)+8*len(payload)
    assert bits[0]==0
    if extended:
        assert (number(bits[1:12])<<18)|number(bits[14:32])==identifier
        assert bits[12:14]==[1,1] and bits[32:35]==[0,0,0]   # SRR, IDE; RTR, r1, r0
        control=35
    else:
        assert number(bits[1:12])==identifier
        assert bits[12:15]==[0,0,0]                          # RTR, IDE, r0
        control=15
    assert number(bits[control:control+4])==len(payload)
    data=bits[control+4:-15]
    assert bytes(number(data[i:i+8]) for i in range(0,len(data),8))==payload
    # Polynomial long division: a frame followed by its CRC leaves no remainder.
    remainder=number(bits)
    for shift in range(len(bits)-16,-1,-1):
        if remainder>>(shift+15)&1: remainder^=0xC599<<shift
    assert remainder==0


def test_lower_id_wins_simultaneous_arbitration():
    ecus=[Ecu("low",0x80,20,lambda t:b"low"),Ecu("high",0x120,20,lambda t:b"high")]
    log=simulate_bus(ecus,10)
    assert log[0]["source"]=="low"
    assert "high" in log[0]["arbitration_losers"]
    assert log[1]["source"]=="high"


@pytest.mark.parametrize("standard,extended,winner",[
    (0x100,0x800,"ext"),            # base identifier 0 is dominant over 0x100
    (0x100,0x100<<18,"std"),        # same base: the standard frame's RTR and IDE bits win
    (0x100,(0x101<<18)|5,"std"),
    (0x100,(0x0FF<<18)|5,"ext")])
def test_standard_and_extended_frames_arbitrate_bitwise(standard,extended,winner):
    log=simulate_bus([Ecu("std",standard,10,lambda t:b"a"),
                      Ecu("ext",extended,10,lambda t:b"b",extended=True)],10)
    assert [row["source"] for row in log]==[winner,"std" if winner=="ext" else "ext"]


def test_seedless_schedule_is_deterministic():
    ecus=[Ecu("a",0x100,10,lambda t:bytes([t%256]))]
    assert simulate_bus(ecus,30)==simulate_bus(ecus,30)


@pytest.mark.parametrize("bitrate",[125_000,500_000,1_000_000])
def test_timing_follows_bit_count_and_intermission(bitrate):
    ecus=[Ecu("a",0x80,10,lambda t:bytes(8)),Ecu("b",0x120,10,lambda t:bytes(8))]
    first,second=simulate_bus(ecus,10,bitrate)
    assert first["end_ms"]-first["start_ms"]==pytest.approx(first["bit_count"]*1000/bitrate)
    assert second["start_ms"]-first["end_ms"]==pytest.approx(3000/bitrate)


def test_error_injection_is_reported_after_lost_arbitration():
    ecus=[Ecu("a",0x80,10,lambda t:b"\x01"),Ecu("b",0x100,10,lambda t:b"\x01")]
    log=simulate_bus(ecus,20,error_injections={("b",0):"bit_error"})
    assert [(row["source"],row["release_ms"],row["error"]) for row in log]==[
        ("a",0,None),("b",0,"bit_error"),("a",10,None),("b",10,None)]
    assert log[1]["status"]=="error"


def test_every_released_frame_is_sent():
    ecus=[Ecu(f"e{k}",0x100+k,10,lambda t:b"a") for k in range(12)]
    log=simulate_bus(ecus,10)
    assert [row["source"] for row in log]==[f"e{k}" for k in range(12)]
    assert [row["retry_count"] for row in log]==list(range(12))


def test_overloaded_bus_keeps_each_ecu_in_order():
    ecus=[Ecu("a",0x80,1,lambda t:bytes(8)),Ecu("b",0x120,1,lambda t:bytes(8))]
    log=simulate_bus(ecus,10,125_000)
    assert len(log)==20
    for name in "ab":
        assert [row["release_ms"] for row in log if row["source"]==name]==list(range(10))
    assert all(name not in row["arbitration_losers"] for row in log for name in [row["source"]])


def test_shared_identifier_is_rejected():
    with pytest.raises(ValueError):
        simulate_bus([Ecu("a",0x80,10,lambda t:b"a"),Ecu("b",0x80,10,lambda t:b"b")],10)
