"""Behavioral tests: sorter.st against the virtual conveyor."""

import pytest

from sim import ConveyorSim
from st_runtime import ParseError, parse_st


def test_sorter_st_structure():
    units = parse_st(open("sorter.st").read())
    assert [u.name for u in units] == ["DebounceFB", "GateFB", "SorterMain"]


def test_malformed_source_rejected_with_line():
    src = open("sorter.st").read().replace("END_PROGRAM", "END_PROGRM", 1)
    with pytest.raises(ParseError, match="line 15[0-9]"):
        parse_st(src)


def test_debounce_rejects_flicker():
    sim = ConveyorSim(pattern=0)
    sim.run(300)
    for _ in range(3):
        sim.run(20, s1_raw=True)
        sim.run(20, s1_raw=False)
    assert sim.fb_state("d1")["out_bit"] is False


def test_debounce_symmetric_latency():
    sim = ConveyorSim(pattern=0)
    sim.run(300)

    def out():
        return sim.fb_state("d1")["out_bit"]

    def cycles_until(pred):
        for i in range(1, 200):
            sim.interp.run_cycle()
            sim.t += 0.001
            if pred():
                return i
        return None

    sim.set(s1_raw=True)
    assert cycles_until(out) == 50             # 50 ms window, 1 ms cycles
    sim.set(s1_raw=False)
    assert cycles_until(lambda: not out()) == 50


def test_divert_at_gate1_full_cycle():
    sim = ConveyorSim(pattern=1)
    sim.run(300)
    sim.run(150, s1_raw=True)
    assert sim.get("gate1_sol") is True        # latched
    assert sim.get("conveyor_run") is True
    sim.run(200, s1_raw=True)
    sim.run(150, s1_raw=False)                 # item passes
    sim.run(300, s1_raw=False, extend_fb1=False)
    assert sim.get("gate1_sol") is False       # retracted
    assert sim.get("bin1_count") == 1
    assert sim.get("jam_latched") is False


def test_no_divert_without_pattern_bit():
    sim = ConveyorSim(pattern=0)
    sim.run(300)
    sim.run(300, s1_raw=True)
    sim.run(300, s1_raw=False)
    assert sim.get("gate1_sol") is False
    assert sim.get("bin1_count") == 0


def test_flicker_at_diverting_gate_fires_nothing():
    sim = ConveyorSim(pattern=2)
    sim.run(300)
    for _ in range(5):
        sim.run(30, s2_raw=True)
        sim.run(20, s2_raw=False)
    sim.run(300, s2_raw=False)
    assert sim.get("gate2_sol") is False
    assert sim.get("bin2_count") == 0
    assert sim.get("jam_latched") is False


def test_pattern7_diverts_at_all_gates():
    sim = ConveyorSim(pattern=7)
    sim.run(300)
    for sensor in ("s1_raw", "s2_raw", "s3_raw"):
        sim.run(150, **{sensor: True})
        sim.run(250, **{sensor: True})
        sim.run(250, **{sensor: False})
    assert (sim.get("bin1_count"), sim.get("bin2_count"),
            sim.get("bin3_count")) == (1, 1, 1)


def test_missing_feedback_latches_jam_and_interlock():
    sim = ConveyorSim(pattern=1)
    sim.run(300)
    t_on = jam_at = None
    for i in range(600):
        sim.run(1, s1_raw=(i < 400), extend_fb1=False)
        if t_on is None and sim.get("gate1_sol"):
            t_on = sim.t
        if sim.get("jam_latched") and jam_at is None:
            jam_at = sim.t
    assert jam_at is not None
    assert (jam_at - t_on) * 1000 == pytest.approx(200, abs=2)
    assert sim.get("conveyor_run") is False
    assert not any(sim.get(s) for s in
                   ("gate1_sol", "gate2_sol", "gate3_sol"))


def test_jam_reset_clears_and_restarts():
    sim = ConveyorSim(pattern=1)
    sim.run(300)
    for _ in range(400):
        sim.run(1, s1_raw=True, extend_fb1=False)
    assert sim.get("jam_latched") is True
    sim.run(50, s1_raw=False, jam_reset=True)
    sim.run(300, s1_raw=False, jam_reset=False)
    assert sim.get("jam_latched") is False
    assert sim.get("conveyor_run") is True


def test_parked_item_jams_after_3s():
    sim = ConveyorSim(pattern=0)
    sim.run(300)
    sim.run(2900, s4_raw=True)
    assert sim.get("jam_latched") is False
    sim.run(200, s4_raw=True)
    assert sim.get("jam_latched") is True
    assert sim.get("conveyor_run") is False


def test_pass_counter_edges():
    sim = ConveyorSim(pattern=0)
    sim.run(300)
    sim.run(100, s4_raw=True)
    sim.run(500, s4_raw=False)
    assert sim.get("pass_count") == 1         # no double count while held
    for _ in range(2):
        sim.run(100, s4_raw=True)
        sim.run(200, s4_raw=False)
    assert sim.get("pass_count") == 3
