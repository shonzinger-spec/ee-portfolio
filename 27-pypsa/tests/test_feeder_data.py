"""Tests for the published Baran & Wu table, tree utilities and rating rule."""

from __future__ import annotations

import math

import pytest

from feeder33 import config, feeder_data as fd


def test_published_totals_exact():
    p, q = fd.total_loads()
    assert p == pytest.approx(3.715, abs=1e-12)
    assert q == pytest.approx(2.300, abs=1e-12)
    assert fd.PUBLISHED_TOTAL_LOAD_MW == pytest.approx(3.715, abs=1e-12)
    assert fd.PUBLISHED_TOTAL_REACTIVE_MVAR == pytest.approx(2.300, abs=1e-12)


def test_table_shape():
    assert len(fd.bus_names()) == 33
    assert len(fd.branches()) == 32
    assert len(fd.loads_p_mw()) == 32          # bus 1 carries no load
    assert config.SLACK_BUS == "bus_01"        # substation = published bus 1
    assert "bus_01" not in fd.loads_p_mw()
    assert "bus_01" not in fd.loads_q_mvar()


def test_branch_names_unique_and_numbered():
    names = [br.name for br in fd.branches()]
    assert len(set(names)) == 32
    assert names[0] == "br_01_01_02"
    assert names[-1] == "br_32_08_33"


def test_radial_tree_valid():
    parent, children, order = fd.build_tree(fd.branches(), expected_buses=fd.bus_names())
    assert order[0] == "bus_01"
    assert len(order) == 33
    assert len(parent) == 32
    for bus, (br, par) in parent.items():
        assert par == br.bus_from and bus == br.bus_to


def test_tree_rejects_disconnected_branch():
    with pytest.raises(fd.TopologyError):
        fd.build_tree(fd.branches(exclude=("br_17_17_18",)), expected_buses=fd.bus_names())


def test_tree_rejects_duplicate_branch():
    brs = fd.branches()
    with pytest.raises(fd.TopologyError):
        fd.build_tree(brs + [brs[0]])


def test_tree_rejects_flipped_branch():
    brs = fd.branches()
    flipped = fd.Branch(brs[0].name, brs[0].bus_to, brs[0].bus_from,
                        brs[0].r_ohm, brs[0].x_ohm)
    with pytest.raises(fd.TopologyError):
        fd.build_tree([flipped] + brs[1:])


def test_downstream_flow_sums_hand_checked():
    """Hand sum: branch 1 carries all 32 loads; leaf branches carry one bus."""
    flows = fd.branch_flows_at_full_load()
    assert flows["br_01_01_02"] == pytest.approx((3.715, 2.300), abs=1e-12)
    assert flows["br_17_17_18"] == pytest.approx((0.090, 0.040), abs=1e-12)
    assert flows["br_32_08_33"] == pytest.approx((0.060, 0.040), abs=1e-12)
    # Branch 2 excludes bus 2 and the 19-22 lateral: 3.715 - 0.10 - 0.36
    assert flows["br_02_02_03"][0] == pytest.approx(3.255, abs=1e-12)


def test_rating_rule_hand_values():
    ratings = fd.branch_ratings_mva()
    s1 = math.hypot(3.715, 2.300)
    assert ratings["br_01_01_02"] == pytest.approx(1.5 * s1, abs=1e-9)
    # Branch 16 base apparent flow = hypot(0.15, 0.06) = 0.1616 -> floor binds
    assert ratings["br_16_16_17"] == pytest.approx(1.0, abs=1e-12)


def test_ratings_respect_floor():
    ratings = fd.branch_ratings_mva()
    assert len(ratings) == 32
    assert all(s >= config.RATING_FLOOR_MVA - 1e-12 for s in ratings.values())
    assert max(ratings.values()) == pytest.approx(1.5 * math.hypot(3.715, 2.3), abs=1e-9)


def test_published_reference_constants():
    assert fd.PUBLISHED_V_MIN_PU == pytest.approx(0.9131, abs=1e-12)
    assert "Baran" in fd.CITATION and "1989" in fd.CITATION


def test_exclude_helper_removes_exactly_one_branch():
    assert len(fd.branches(exclude=("br_17_17_18",))) == 31
    assert "br_17_17_18" not in {b.name for b in fd.branches(exclude=("17-18",))}


def test_per_branch_impedances_spot_check():
    brs = {b.name: b for b in fd.branches()}
    assert brs["br_01_01_02"].r_ohm == pytest.approx(0.0922, abs=1e-12)
    assert brs["br_01_01_02"].x_ohm == pytest.approx(0.0470, abs=1e-12)
    assert brs["br_19_19_20"].r_ohm == pytest.approx(1.5042, abs=1e-12)
    assert brs["br_19_19_20"].x_ohm == pytest.approx(1.3554, abs=1e-12)
