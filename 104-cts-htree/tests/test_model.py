import json
import math
import random
import subprocess
import sys
from dataclasses import replace

import networkx as nx
import numpy as np
import pytest

from cts_htree.model import (Buffer, Design, Sink, analyze, balanced_tree, build_htree, optimize, skew_with_variation)

B1, B2 = Buffer("B1", 12.0, 1.0, 1.5, 1.0), Buffer("B2", 6.0, 2.0, 2.0, 1.8)


def design(sinks, **change):
    return replace(Design(4000.0, 3000.0, tuple(sinks), 0.08, 0.18, 30.0, (B1, B2)), **change)


def random_design(seed, count=None):
    rng = random.Random(seed)
    count = count or rng.randint(2, 12)
    return design([Sink(f"S{k}", rng.uniform(0, 4000), rng.uniform(0, 3000), rng.uniform(0, 30)) for k in range(count)])


def settle_times(graph, d, by_level, name):
    """Elmore delay measured from the circuit itself.

    Each part driven by one source is solved as a resistor network. The delay is the
    area between a step at the source and the voltage that it causes at each node.
    """
    buffered = {n: by_level.get(x["level"]) if x["kind"] == "hub" and n != "root" else None for n, x in graph.nodes(data=True)}

    def stage(start, resistance):
        nodes, todo = [start], [start]
        while todo:
            n = todo.pop()
            if n != start and buffered[n]:
                continue
            for child in graph.successors(n):
                nodes.append(child)
                todo.append(child)
        at = {n: k for k, n in enumerate(nodes)}
        conductance, capacitance = np.zeros((len(nodes),) * 2), np.zeros(len(nodes))
        conductance[0, 0] = 1 / resistance
        for n in nodes:
            capacitance[at[n]] += graph.nodes[n].get("sink_cap_ff", 0)
            if n != start and buffered[n]:
                capacitance[at[n]] += buffered[n].input_capacitance_ff
                continue
            for child in graph.successors(n):
                e = graph.edges[n, child]
                g = 1 / max(e["resistance_ohm"], 1e-5)
                i, j = at[n], at[child]
                conductance[[i, j], [i, j]] += g
                conductance[[i, j], [j, i]] -= g
                capacitance[[i, j]] += e["capacitance_ff"] / 2
        return dict(zip(nodes, np.linalg.solve(conductance, capacitance) * 1e-3))

    path = nx.shortest_path(graph, "root", f"sink:{name}")
    time, start, resistance = 0.0, "root", d.driver_resistance_ohm
    for n in path[1:]:
        if buffered[n] or n == path[-1]:
            time += stage(start, resistance)[n]
            if buffered[n]:
                time += buffered[n].intrinsic_delay_ps
                start, resistance = n, buffered[n].output_resistance_ohm
    return time


@pytest.mark.parametrize("by_level", [{}, {1: B2}, {2: B1}, {1: B2, 2: B1}, {3: B2}])
def test_delay_matches_the_circuit(by_level):
    for seed in range(8):
        d = random_design(seed, 7)
        for graph in (build_htree(d), balanced_tree(d, by_level)):
            result = analyze(graph, d, by_level)
            for name in ("S0", "S4"):
                assert result["sink_arrival_ps"][name] == pytest.approx(settle_times(graph, d, by_level, name), rel=1e-6)


def test_single_wire_by_hand():
    d = design([Sink("A", 2005, 1500, 4.0)], driver_resistance_ohm=10.0)
    expected = (10.0 * (0.9 + 4.0) + 0.4 * (4.0 + 0.45)) * 1e-3
    for graph in (build_htree(d), balanced_tree(d)):
        assert analyze(graph, d)["sink_arrival_ps"]["A"] == pytest.approx(expected)


def test_branch_point_without_a_buffer_adds_no_driver():
    # Cutting a wire in two must not change its delay.
    d = design([Sink("A", 3000, 1500, 4.0)])
    graph = build_htree(d)
    whole = analyze(graph, d)["max_delay_ps"]
    graph.remove_edge("root", "sink:A")
    graph.add_node("joint", x_um=2500, y_um=1500, kind="hub", level=1)
    for a, b in (("root", "joint"), ("joint", "sink:A")):
        graph.add_edge(a, b, length_um=500, resistance_ohm=40.0, capacitance_ff=90.0)
    assert analyze(graph, d)["max_delay_ps"] == pytest.approx(whole)


def test_simple_tree_is_repeatable_and_complete():
    d = random_design(1, 9)
    first, second = build_htree(d), build_htree(d)
    assert nx.is_arborescence(first) and list(first.edges) == list(second.edges)
    assert {x["sink_name"] for _, x in first.nodes(data=True) if x["kind"] == "sink"} == {s.name for s in d.sinks}
    for a, b, e in first.edges(data=True):
        p, q = first.nodes[a], first.nodes[b]
        assert e["length_um"] == pytest.approx(abs(p["x_um"] - q["x_um"]) + abs(p["y_um"] - q["y_um"]))
    four = design([Sink("A", 0, 0, 1), Sink("B", 4000, 0, 1), Sink("C", 0, 1000, 1), Sink("D", 4000, 1000, 1)])
    assert {(x["x_um"], x["y_um"]) for _, x in build_htree(four).nodes(data=True) if x["level"] == 1} == {(0, 500), (4000, 500)}


@pytest.mark.parametrize("by_level", [{}, {1: B2, 2: B1}, {2: B2, 3: B1}])
def test_balanced_tree_reaches_every_sink_together(by_level):
    detours = 0
    for seed in range(60):
        d = random_design(seed)
        graph = balanced_tree(d, by_level)
        assert nx.is_arborescence(graph)
        assert sum(x["kind"] == "sink" for _, x in graph.nodes(data=True)) == len(d.sinks)
        assert analyze(graph, d, by_level)["skew_ps"] < 1e-8
        for a, b, e in graph.edges(data=True):
            p, q = graph.nodes[a], graph.nodes[b]
            direct = abs(p["x_um"] - q["x_um"]) + abs(p["y_um"] - q["y_um"])
            assert e["length_um"] >= direct - 1e-6
            assert e["detour_um"] == pytest.approx(e["length_um"] - direct, abs=1e-6)
            assert e["resistance_ohm"] == pytest.approx(0.08 * e["length_um"])
            assert e["capacitance_ff"] == pytest.approx(0.18 * e["length_um"])
            detours += e["detour_um"] > 1
    assert detours > 5


def test_balanced_tree_wastes_no_wire_when_sinks_are_alike():
    d = design([Sink("A", 500, 500, 3), Sink("B", 3500, 500, 3)])
    graph = balanced_tree(d)
    top = next(x for _, x in graph.nodes(data=True) if x["level"] == 1)
    assert (top["x_um"], top["y_um"]) == (2000, 500)
    assert sum(e["detour_um"] for _, _, e in graph.edges(data=True)) == 0
    same = design([Sink("A", 10, 10, 0), Sink("B", 10, 10, 0)])
    assert analyze(balanced_tree(same), same)["skew_ps"] == 0


def test_optimizer_finds_the_best_of_all_choices():
    d = random_design(3, 8)
    choices = [{k: b for k, b in ((1, a), (2, c)) if b} for a in (None, B1, B2) for c in (None, B1, B2)]
    fast = optimize(d, 1.0, 2)
    assert fast["evaluated_candidates"] == 9 and fast["target_met"]
    assert fast["max_delay_ps"] == pytest.approx(min(analyze(balanced_tree(d, by), d, by)["max_delay_ps"] for by in choices))
    simple = optimize(d, 0.001, 2, balanced=False)
    assert not simple["target_met"]
    assert simple["skew_ps"] == pytest.approx(min(analyze(build_htree(d), d, by)["skew_ps"] for by in choices))
    assert simple["tree_edges"] == simple["tree_nodes"] - 1


def test_buffers_sit_only_on_branch_points():
    d = design([Sink("A", 0, 0, 3), Sink("B", 100, 0, 3), Sink("C", 4000, 0, 3)])
    levels = {x["level"] for _, x in balanced_tree(d).nodes(data=True) if x["kind"] == "sink"}
    assert 2 in levels
    area = analyze(balanced_tree(d, {2: B2}), d, {2: B2})["buffer_area_um2"]
    hubs = sum(x["kind"] == "hub" and x["level"] == 2 for _, x in balanced_tree(d).nodes(data=True))
    assert area == pytest.approx(1.8 * hubs)


def test_variation():
    d = design([Sink("A", 1000, 1500, 3), Sink("B", 3000, 1500, 3)])
    graph = balanced_tree(d)
    none = skew_with_variation(graph, d, spread=0.0, chips=20)
    assert none["skew_19_of_20_chips_stay_below_ps"] == pytest.approx(0, abs=1e-9)
    some, more = (skew_with_variation(graph, d, spread=s, chips=2000) for s in (0.02, 0.04))
    assert more["median_skew_ps"] == pytest.approx(2 * some["median_skew_ps"], rel=0.1)
    # Two equal wires: R changes the delay by R(C/2 + load), C by R*C/2 in its own wire.
    r, c = 80.0, 180.0
    sigma = 0.02 * math.sqrt(2) * 1e-3 * math.hypot(r * (c / 2 + 3), r * c / 2)
    assert some["median_skew_ps"] == pytest.approx(0.6745 * sigma, rel=0.08)
    assert some["skew_19_of_20_chips_stay_below_ps"] == pytest.approx(1.96 * sigma, rel=0.08)
    assert some == skew_with_variation(graph, d, spread=0.02, chips=2000)
    one = {1: B2}
    varied = [analyze(balanced_tree(d, one), d, one, random.Random(k), 0.05)["max_delay_ps"] for k in range(50)]
    fixed_wires = replace(d, wire_resistance_ohm_per_um=1e-9, wire_capacitance_ff_per_um=1e-9)
    buffers_only = [analyze(balanced_tree(fixed_wires, one), fixed_wires, one, random.Random(k), 0.05)["max_delay_ps"] for k in range(50)]
    assert np.std(varied) > 0
    assert np.std(buffers_only) == pytest.approx(0.05 * 2.0, rel=0.3)


@pytest.mark.parametrize("change,message", [
    ({"sinks": (Sink("A", 5000, 5, 1),)}, "outside"), ({"sinks": ()}, "at least one sink"), ({"sinks": (Sink("A", 1, 1, 1),) * 2}, "unique"),
    ({"sinks": (Sink("A", math.nan, 1, 1),)}, "valid"), ({"buffers": ()}, "buffer"), ({"driver_resistance_ohm": math.nan}, "finite"),
    ({"buffers": (Buffer("B", math.nan, 1, 1, 1),)}, "buffer"), ({"width_um": 0}, "positive")])
def test_bad_designs_are_refused(change, message):
    with pytest.raises(ValueError, match=message):
        replace(random_design(1), **change).validate()


def test_bad_search_settings_are_refused():
    for target in (0, math.nan, -1):
        with pytest.raises(ValueError, match="target"):
            optimize(random_design(1), target)
    for depth in (-1, 7, 2.5, math.nan, True):
        with pytest.raises(ValueError, match="depth"):
            optimize(random_design(1), 1.0, depth)


def test_command_line(tmp_path):
    path, out = tmp_path / "die.json", tmp_path / "out.json"
    raw = {"width_um": 4000, "height_um": 3000, "wire_resistance_ohm_per_um": 0.08, "wire_capacitance_ff_per_um": 0.18,
           "driver_resistance_ohm": 30, "max_buffer_depth": 2, "buffers": [B2.__dict__],
           "sinks": [{"name": f"S{k}", "x_um": x, "y_um": y, "capacitance_ff": 3} for k, (x, y) in enumerate(((100, 100), (3900, 200), (2000, 2900)))]}
    path.write_text(json.dumps(raw))
    command = [sys.executable, "-m", "cts_htree", "--input", str(path), "--output", str(out)]
    done = subprocess.run(command, check=True, capture_output=True, text=True)
    result = json.loads(out.read_text())
    assert result["target_met"] and not result["target_met_on_19_of_20_chips"]
    assert "met on paper" in done.stdout
    assert result["simple_tree"]["skew_ps"] > 1
    del raw["sinks"]
    path.write_text(json.dumps(raw))
    bad = subprocess.run(command, capture_output=True, text=True)
    assert bad.returncode == 2 and "Traceback" not in bad.stderr
