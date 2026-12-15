"""Unit tests for the Manchester codec, word format and BC/RT/BM bus."""

import pytest

from bus1553 import (Bus, ManchesterError, ParityError, RT, SyncError,
                     check_parity, decode_bits, decode_word, encode_bits,
                     encode_word, pack_cmd, parity_bit, unpack_cmd)


def test_manchester_convention_and_roundtrip():
    assert encode_bits([1, 0, 1]) == [1, 0, 0, 1, 1, 0]
    bits = [(i * 13 + 5) % 2 for i in range(100)]
    assert decode_bits(encode_bits(bits)) == bits


def test_manchester_violation():
    with pytest.raises(ManchesterError):
        decode_bits([1, 1])
    with pytest.raises(ManchesterError):
        decode_bits([0, 0])


def test_parity_odd():
    assert parity_bit([1] * 16) == 1
    assert parity_bit([1] * 15 + [0]) == 0
    assert check_parity([1] * 16 + [1])
    assert not check_parity([1] * 16 + [0])


def test_word_roundtrip_and_fields():
    cw = encode_word("cmd", pack_cmd(5, 1, 1, 3))
    assert len(cw) == 40
    kind, bits = decode_word(cw)
    assert kind == "cmd"
    f = unpack_cmd(bits)
    assert (f["addr"], f["tr"], f["subaddr"], f["count"]) == (5, 1, 1, 3)
    dw = encode_word("data", [1] * 16)
    assert decode_word(dw)[0] == "data"


def test_word_errors():
    cw = encode_word("cmd", pack_cmd(1, 0, 1, 1))
    bad = list(cw)
    bad[16] ^= 1
    bad[17] ^= 1
    with pytest.raises(ParityError):
        decode_word(bad)
    bad_sync = [1, 0, 1, 0, 1, 0] + cw[6:]
    with pytest.raises(SyncError):
        decode_word(bad_sync)


def test_bus_schedule_and_timeout():
    bus = Bus()
    bus.add_rt(RT(addr=5, alive=True, status=0x0800, data={1: [0x1111]}))
    bus.add_rt(RT(addr=9, alive=False))
    events = bus.bc.run_schedule([(5, 1, 1, 1), (9, 1, 1, 1)])
    kinds = [e["ev"] for e in events]
    assert kinds.count("cmd") == 2
    assert kinds.count("timeout") == 2
    assert kinds.count("fault") == 1
    assert bus.bc.faults == [9]
    assert all(src in ("BC", "RT5") for src, _k, _b in bus.bm.log)


def test_bc_to_rt_payload():
    bus = Bus()
    bus.add_rt(RT(addr=5, alive=True, status=0x0800))
    events = bus.bc.run_schedule([(5, 2, 2, 0, [0xAAAA, 0xBBBB])])
    data = [e["word"] for e in events if e["ev"] == "data"]
    assert data == [0xAAAA, 0xBBBB]
    assert any(e["ev"] == "status" for e in events)
