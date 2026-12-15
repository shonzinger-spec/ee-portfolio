import networkx as nx
import pytest

from cts_htree.model import Buffer, Design, Sink, analyze, build_htree, optimize


def small_design():
    return Design(100.0, 100.0,
                  (Sink("A", 10.0, 10.0, 4.0), Sink("B", 90.0, 10.0, 4.0),
                   Sink("C", 10.0, 90.0, 4.0), Sink("D", 90.0, 90.0, 4.0)),
                  wire_resistance_ohm_per_um=0.08,
                  wire_capacitance_ff_per_um=0.18,
                  driver_resistance_ohm=10.0,
                  buffers=(Buffer("B1", 12.0, 1.0, 1.5, 1.0),
                           Buffer("B2", 6.0, 2.0, 2.0, 1.8)))


def test_tree_is_deterministic_rooted_and_covers_all_sinks():
    design = small_design()
    first, second = build_htree(design), build_htree(design)
    assert nx.is_arborescence(first)
    assert list(first.edges) == list(second.edges)
    assert {d.get("sink_name") for _, d in first.nodes(data=True) if d["kind"] == "sink"} == {"A", "B", "C", "D"}
    assert all(data["length_um"] >= 0 for _, _, data in first.edges(data=True))


def test_elmore_delay_matches_single_wire_analytic_case():
    design = Design(20, 20, (Sink("A", 15, 10, 4.0),), 0.08, 0.18, 10.0,
                    (Buffer("B1", 12, 1, 1.5, 1),))
    graph = build_htree(design)
    # Root at (10,10), 5 um wire: R=0.4 ohm, Cwire=0.9 fF.
    # Delay = Rdriver*(Cwire+Cload) + Rwire*(Cload+Cwire/2), in ps.
    expected = 10.0 * (0.9 + 4.0) * 1e-3 + 0.4 * (4.0 + 0.45) * 1e-3
    assert analyze(graph, design)["sink_arrival_ps"]["A"] == pytest.approx(expected)


def test_optimizer_reports_target_status_and_evaluated_search_space():
    design = small_design()
    result = optimize(design, skew_target_ps=0.001, max_buffer_depth=2)
    assert result["evaluated_candidates"] == 9
    assert result["skew_ps"] >= 0
    assert result["target_met"] == (result["skew_ps"] <= 0.001)
    assert result["tree_edges"] == result["tree_nodes"] - 1


def test_invalid_sink_and_target_are_rejected():
    with pytest.raises(ValueError, match="outside"):
        Design(10, 10, (Sink("A", 11, 5, 1),)).validate()
    with pytest.raises(ValueError, match="target"):
        optimize(small_design(), 0)
