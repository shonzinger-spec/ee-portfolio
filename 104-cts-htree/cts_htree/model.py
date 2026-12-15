from __future__ import annotations

from dataclasses import dataclass
from itertools import product
import math

import networkx as nx


@dataclass(frozen=True)
class Sink:
    name: str
    x_um: float
    y_um: float
    capacitance_ff: float


@dataclass(frozen=True)
class Buffer:
    name: str
    output_resistance_ohm: float
    input_capacitance_ff: float
    intrinsic_delay_ps: float
    area_um2: float


@dataclass(frozen=True)
class Design:
    width_um: float
    height_um: float
    sinks: tuple[Sink, ...]
    wire_resistance_ohm_per_um: float = 0.08
    wire_capacitance_ff_per_um: float = 0.18
    driver_resistance_ohm: float = 30.0
    buffers: tuple[Buffer, ...] = (
        Buffer("BUF_X1", 30.0, 1.0, 2.0, 1.0),
        Buffer("BUF_X2", 15.0, 1.8, 2.4, 1.8),
        Buffer("BUF_X4", 7.5, 3.2, 3.1, 3.2),
    )

    def validate(self) -> None:
        vals = (self.width_um, self.height_um, self.wire_resistance_ohm_per_um,
                self.wire_capacitance_ff_per_um, self.driver_resistance_ohm)
        if any(not math.isfinite(v) or v <= 0 for v in vals):
            raise ValueError("die dimensions and RC parameters must be finite and positive")
        if not self.sinks or len({s.name for s in self.sinks}) != len(self.sinks):
            raise ValueError("at least one sink with a unique name is required")
        for sink in self.sinks:
            if not sink.name or not all(math.isfinite(v) for v in (sink.x_um, sink.y_um, sink.capacitance_ff)):
                raise ValueError("sink names and geometry must be valid")
            if not (0 <= sink.x_um <= self.width_um and 0 <= sink.y_um <= self.height_um) or sink.capacitance_ff < 0:
                raise ValueError(f"sink {sink.name} lies outside the die or has negative capacitance")
        if not self.buffers:
            raise ValueError("at least one buffer candidate is required")
        for b in self.buffers:
            if not b.name or not all(math.isfinite(v) and v > 0 for v in
                                     (b.output_resistance_ohm, b.input_capacitance_ff, b.intrinsic_delay_ps, b.area_um2)):
                raise ValueError("buffer parameters must be finite and positive")


def build_htree(design: Design) -> nx.DiGraph:
    """Build a deterministic rectilinear recursive median tree over the sink set."""
    design.validate()
    graph = nx.DiGraph()
    graph.add_node("root", x_um=design.width_um / 2, y_um=design.height_um / 2,
                   kind="hub", level=0)
    sinks = sorted(design.sinks, key=lambda s: s.name)
    counter = 0

    def rec(parent: str, members: list[Sink], level: int) -> None:
        nonlocal counter
        if len(members) == 1:
            sink = members[0]
            node = f"sink:{sink.name}"
            graph.add_node(node, x_um=sink.x_um, y_um=sink.y_um, kind="sink", level=level + 1,
                           sink_name=sink.name, sink_cap_ff=sink.capacitance_ff)
            connect(parent, node)
            return
        span_x = max(s.x_um for s in members) - min(s.x_um for s in members)
        span_y = max(s.y_um for s in members) - min(s.y_um for s in members)
        axis = "x_um" if span_x >= span_y else "y_um"
        members.sort(key=lambda s: (getattr(s, axis), s.name))
        mid = len(members) // 2
        for side, group in enumerate((members[:mid], members[mid:])):
            counter += 1
            node = f"hub:{counter}"
            graph.add_node(node, x_um=sum(s.x_um for s in group) / len(group),
                           y_um=sum(s.y_um for s in group) / len(group), kind="hub", level=level + 1)
            connect(parent, node)
            rec(node, group, level + 1)

    def connect(parent: str, child: str) -> None:
        x1, y1 = graph.nodes[parent]["x_um"], graph.nodes[parent]["y_um"]
        x2, y2 = graph.nodes[child]["x_um"], graph.nodes[child]["y_um"]
        length = abs(x2 - x1) + abs(y2 - y1)
        graph.add_edge(parent, child, length_um=length,
                       resistance_ohm=length * design.wire_resistance_ohm_per_um,
                       capacitance_ff=length * design.wire_capacitance_ff_per_um)

    rec("root", sinks, 0)
    if not nx.is_directed_acyclic_graph(graph) or not nx.is_arborescence(graph):
        raise ArithmeticError("generated clock topology is not a rooted tree")
    return graph


def analyze(graph: nx.DiGraph, design: Design,
            buffer_by_level: dict[int, Buffer] | None = None) -> dict:
    """Return sink Elmore arrivals (ps) using lumped half-wire capacitance."""
    buffer_by_level = buffer_by_level or {}
    buffers = {n: buffer_by_level.get(data["level"]) for n, data in graph.nodes(data=True)}

    def effective_cap(node: str) -> float:
        buf = buffers[node]
        if buf is not None:
            return buf.input_capacitance_ff
        own = graph.nodes[node].get("sink_cap_ff", 0.0)
        return own + sum(graph.edges[node, child]["capacitance_ff"] + effective_cap(child)
                         for child in graph.successors(node))

    arrivals: dict[str, float] = {}

    def descend(node: str, arrival_ps: float) -> None:
        children = list(graph.successors(node))
        if not children:
            sink_name = graph.nodes[node]["sink_name"]
            arrivals[sink_name] = arrival_ps
            return
        buf = buffers[node]
        drive_r = buf.output_resistance_ohm if buf else design.driver_resistance_ohm
        total_load = sum(graph.edges[node, child]["capacitance_ff"] + effective_cap(child)
                         for child in children)
        stage_delay = (buf.intrinsic_delay_ps if buf else 0.0) + drive_r * total_load * 1e-3
        for child in children:
            edge = graph.edges[node, child]
            edge_delay = edge["resistance_ohm"] * (effective_cap(child) + edge["capacitance_ff"] / 2) * 1e-3
            descend(child, arrival_ps + stage_delay + edge_delay)

    descend("root", 0.0)
    values = list(arrivals.values())
    return {"sink_arrival_ps": arrivals, "max_delay_ps": max(values),
            "min_delay_ps": min(values), "skew_ps": max(values) - min(values),
            "buffer_area_um2": sum(b.area_um2 for n, b in buffers.items() if b is not None)}


def optimize(design: Design, skew_target_ps: float = 1.0, max_buffer_depth: int = 3) -> dict:
    if not math.isfinite(skew_target_ps) or skew_target_ps <= 0:
        raise ValueError("skew target must be finite and positive")
    if not 0 <= max_buffer_depth <= 6:
        raise ValueError("max_buffer_depth must be between zero and six")
    graph = build_htree(design)
    internal_levels = sorted({data["level"] for _, data in graph.nodes(data=True)
                              if data["kind"] == "hub" and data["level"] > 0})
    levels = internal_levels[:max_buffer_depth]
    choices = (None, *design.buffers)
    candidates = []
    for selected in product(choices, repeat=len(levels)):
        by_level = {level: buf for level, buf in zip(levels, selected) if buf is not None}
        result = analyze(graph, design, by_level)
        result["buffer_by_level"] = {str(k): v.name for k, v in by_level.items()}
        result["target_met"] = result["skew_ps"] <= skew_target_ps
        # Prefer feasible solutions; then skew, max delay, and area, in that order.
        result["objective"] = (0 if result["target_met"] else 1,
                                result["skew_ps"] if result["target_met"] else result["skew_ps"] - skew_target_ps,
                                result["max_delay_ps"], result["buffer_area_um2"])
        candidates.append(result)
    best = min(candidates, key=lambda result: result["objective"])
    best["evaluated_candidates"] = len(candidates)
    best["tree_nodes"] = graph.number_of_nodes()
    best["tree_edges"] = graph.number_of_edges()
    best["target_skew_ps"] = skew_target_ps
    best["optimization_note"] = "Exhaustive over uniform buffer choices at each of the first configured internal hub levels."
    return best
