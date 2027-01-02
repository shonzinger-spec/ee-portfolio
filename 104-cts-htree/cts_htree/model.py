from __future__ import annotations

from dataclasses import dataclass
from itertools import product
import math
import random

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
    """Simple tree: split at the median again and again, with each branch point at the average position of its sinks."""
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


def balanced_tree(design: Design, buffer_by_level: dict[int, Buffer] | None = None) -> nx.DiGraph:
    """Tree whose branch points are placed so that every sink gets the clock at the same time.

    Groups are the same median splits. Working from the sinks up, each pair of
    branches is joined at the point on the wire between them where both delays are
    equal. If even the near end is too early, its wire is made longer with a detour.
    """
    design.validate()
    buffer_by_level = buffer_by_level or {}
    r, c = design.wire_resistance_ohm_per_um * 1e-3, design.wire_capacitance_ff_per_um  # ps per (fF um), fF per um
    graph = nx.DiGraph()
    graph.add_node("root", x_um=design.width_um / 2, y_um=design.height_um / 2, kind="hub", level=0)
    counter = 0

    def wire(parent: str, child: str, length: float) -> None:
        direct = abs(graph.nodes[parent]["x_um"] - graph.nodes[child]["x_um"]) + \
            abs(graph.nodes[parent]["y_um"] - graph.nodes[child]["y_um"])
        graph.add_edge(parent, child, length_um=length, detour_um=max(0.0, length - direct),
                       resistance_ohm=length * design.wire_resistance_ohm_per_um, capacitance_ff=length * c)

    def grow(members: list[Sink], level: int) -> tuple[str, float, float]:
        """Node, delay from it to its sinks, and the load it presents."""
        nonlocal counter
        if len(members) == 1:
            sink = members[0]
            node = f"sink:{sink.name}"
            graph.add_node(node, x_um=sink.x_um, y_um=sink.y_um, kind="sink", level=level,
                           sink_name=sink.name, sink_cap_ff=sink.capacitance_ff)
            return node, 0.0, sink.capacitance_ff
        spans = {axis: max(getattr(s, axis) for s in members) - min(getattr(s, axis) for s in members) for axis in ("x_um", "y_um")}
        axis = "x_um" if spans["x_um"] >= spans["y_um"] else "y_um"
        members = sorted(members, key=lambda s: (getattr(s, axis), s.name))
        half = len(members) // 2
        a, delay_a, load_a = grow(members[:half], level + 1)
        b, delay_b, load_b = grow(members[half:], level + 1)
        ax, ay, bx, by = (graph.nodes[n][k] for n in (a, b) for k in ("x_um", "y_um"))
        distance = abs(bx - ax) + abs(by - ay)

        def reach(early: float, load: float) -> float:
            """Wire length whose delay into this load is `early` ps."""
            return (-load + math.sqrt(load * load + 2 * c * early / r)) / c

        total = load_a + load_b + c * distance
        to_a = ((delay_b - delay_a) / r + distance * (load_b + c * distance / 2)) / total if total else distance / 2
        if to_a < 0:
            to_a, to_b = 0.0, reach(delay_a - delay_b, load_b)
        elif to_a > distance:
            to_a, to_b = reach(delay_b - delay_a, load_a), 0.0
        else:
            to_b = distance - to_a
        along = min(to_a, distance)  # the wire runs in x first, then in y
        x_part = min(along, abs(bx - ax))
        counter += 1
        node = f"hub:{counter}"
        graph.add_node(node, x_um=ax + math.copysign(x_part, bx - ax), y_um=ay + math.copysign(along - x_part, by - ay),
                       kind="hub", level=level)
        wire(node, a, to_a)
        wire(node, b, to_b)
        load = load_a + load_b + c * (to_a + to_b)
        delay = delay_a + r * to_a * (load_a + c * to_a / 2)
        buffer = buffer_by_level.get(level)
        if buffer:
            return node, delay + buffer.intrinsic_delay_ps + buffer.output_resistance_ohm * load * 1e-3, buffer.input_capacitance_ff
        return node, delay, load

    top, _, _ = grow(list(design.sinks), 1)
    wire("root", top, abs(graph.nodes["root"]["x_um"] - graph.nodes[top]["x_um"])
         + abs(graph.nodes["root"]["y_um"] - graph.nodes[top]["y_um"]))
    return graph


def analyze(graph: nx.DiGraph, design: Design, buffer_by_level: dict[int, Buffer] | None = None,
            vary: random.Random | None = None, spread: float = 0.05) -> dict:
    """Return sink Elmore arrivals (ps), with half of each wire's capacitance at either end.

    Only the clock source and real buffers drive anything. A branch point without a
    buffer is just a joint: its load is seen by the driver before it.
    With `vary`, every wire and buffer is randomly stronger or weaker by `spread` (one sigma).
    """
    buffer_by_level = buffer_by_level or {}
    # A buffer belongs to a branch point, never to a sink that happens to be on the same level.
    buffers = {n: buffer_by_level.get(data["level"]) if data["kind"] == "hub" and n != "root" else None
               for n, data in graph.nodes(data=True)}
    factor = (lambda: max(0.1, vary.gauss(1.0, spread))) if vary else (lambda: 1.0)
    wires = {edge: (data["resistance_ohm"] * factor(), data["capacitance_ff"] * factor())
             for *edge, data in ((u, v, d) for u, v, d in graph.edges(data=True)) for edge in [tuple(edge)]}
    strength = {n: (factor(), factor()) for n, b in buffers.items() if b}
    loads: dict[str, float] = {}
    for node in reversed(list(nx.topological_sort(graph))):
        loads[node] = graph.nodes[node].get("sink_cap_ff", 0.0) + sum(
            wires[node, child][1] + (buffers[child].input_capacitance_ff if buffers[child] else loads[child])
            for child in graph.successors(node))
    arrivals: dict[str, float] = {}

    def descend(node: str, arrival_ps: float) -> None:
        buffer = buffers[node]
        if node == "root":
            arrival_ps += design.driver_resistance_ohm * loads[node] * 1e-3
        elif buffer:
            own, drive = strength[node]
            arrival_ps += buffer.intrinsic_delay_ps * own + buffer.output_resistance_ohm * drive * loads[node] * 1e-3
        if graph.nodes[node]["kind"] == "sink":
            arrivals[graph.nodes[node]["sink_name"]] = arrival_ps
        for child in graph.successors(node):
            resistance, capacitance = wires[node, child]
            beyond = buffers[child].input_capacitance_ff if buffers[child] else loads[child]
            descend(child, arrival_ps + resistance * (beyond + capacitance / 2) * 1e-3)

    descend("root", 0.0)
    values = list(arrivals.values())
    return {"sink_arrival_ps": arrivals, "max_delay_ps": max(values),
            "min_delay_ps": min(values), "skew_ps": max(values) - min(values),
            "buffer_area_um2": sum(b.area_um2 for b in buffers.values() if b),
            "wire_length_um": sum(d["length_um"] for _, _, d in graph.edges(data=True))}


def skew_with_variation(graph: nx.DiGraph, design: Design, buffer_by_level: dict[int, Buffer] | None = None,
                        spread: float = 0.05, chips: int = 500, seed: int = 104) -> dict[str, float]:
    """Skew on many made chips, each with its own random wires and buffers."""
    random_source = random.Random(seed)
    skews = sorted(analyze(graph, design, buffer_by_level, random_source, spread)["skew_ps"] for _ in range(chips))
    return {"one_sigma_percent": 100 * spread, "chips": chips, "median_skew_ps": skews[chips // 2],
            "skew_19_of_20_chips_stay_below_ps": skews[min(chips - 1, math.ceil(0.95 * chips) - 1)]}


def optimize(design: Design, skew_target_ps: float = 1.0, max_buffer_depth: int = 3, balanced: bool = True) -> dict:
    """Try every choice of one buffer type, or none, on each of the first branching levels."""
    if not math.isfinite(skew_target_ps) or skew_target_ps <= 0:
        raise ValueError("skew target must be finite and positive")
    if isinstance(max_buffer_depth, bool) or not isinstance(max_buffer_depth, int) or not 0 <= max_buffer_depth <= 6:
        raise ValueError("max_buffer_depth must be between zero and six")
    plain = balanced_tree(design) if balanced else build_htree(design)
    levels = sorted({data["level"] for _, data in plain.nodes(data=True)
                     if data["kind"] == "hub" and data["level"] > 0})[:max_buffer_depth]
    best, best_graph, best_buffers, count = None, None, {}, 0
    for selected in product((None, *design.buffers), repeat=len(levels)):
        by_level = {level: buffer for level, buffer in zip(levels, selected) if buffer is not None}
        graph = balanced_tree(design, by_level) if balanced else plain
        result = analyze(graph, design, by_level)
        count += 1
        result["target_met"] = result["skew_ps"] <= skew_target_ps
        # Among trees that meet the target the fastest wins. Otherwise the least skew does.
        result["objective"] = ((0, result["max_delay_ps"], result["buffer_area_um2"]) if result["target_met"]
                               else (1, result["skew_ps"], result["max_delay_ps"], result["buffer_area_um2"]))
        if best is None or result["objective"] < best["objective"]:
            best, best_graph, best_buffers = result, graph, by_level
    best["buffer_by_level"] = {str(level): buffer.name for level, buffer in best_buffers.items()}
    best["tree"] = "balanced" if balanced else "simple"
    best["detour_um"] = sum(d.get("detour_um", 0.0) for _, _, d in best_graph.edges(data=True))
    best["evaluated_candidates"] = count
    best["tree_nodes"] = best_graph.number_of_nodes()
    best["tree_edges"] = best_graph.number_of_edges()
    best["target_skew_ps"] = skew_target_ps
    best["with_variation"] = skew_with_variation(best_graph, design, best_buffers)
    best["target_met_on_19_of_20_chips"] = best["with_variation"]["skew_19_of_20_chips_stay_below_ps"] <= skew_target_ps
    best["optimization_note"] = "Exhaustive over uniform buffer choices at each of the first configured branching levels."
    return best
