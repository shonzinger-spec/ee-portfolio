import json
import random
import subprocess
import sys

import pytest

from nvic_sim.model import Arrival, IRQ, NVICConfig, Service, simulate


def run(irqs, arrivals, **settings):
    """irqs: name -> (vector, preemption priority, subpriority, handler cycles)"""
    return simulate(NVICConfig({n: IRQ(n, *v) for n, v in irqs.items()}, [Arrival(c, n) for c, n in arrivals], **settings))


def starts(result):
    return [(t["cycle"], t["irq"]) for t in result.trace if t["event"] == "handler_start"]


def ends(result):
    return [(t["cycle"], t["irq"]) for t in result.trace if t["event"] == "handler_end"]


def test_one_interrupt():
    r = run({"a": (16, 1, 0, 30)}, [(5, "a")], entry_cycles=12, return_cycles=10)
    assert starts(r) == [(17, "a")] and ends(r) == [(47, "a")] and r.end_cycle == 57
    assert r.services == [Service("a", 5, 17, 47, 1, 12)] and r.max_latency == {"a": 12}
    assert starts(run({"a": (16, 1, 0, 1)}, [(0, "a")], entry_cycles=1)) == [(1, "a")]


def test_more_urgent_interrupt_preempts_and_the_first_continues():
    r = run({"low": (20, 3, 0, 30), "high": (21, 0, 0, 4)}, [(0, "low"), (5, "high")], entry_cycles=3, tailchain_cycles=2, return_cycles=2)
    assert starts(r) == [(3, "low"), (8, "high")] and ends(r) == [(12, "high"), (42, "low")]  # 2 done, 2 to return, 28 left
    assert r.preemptions == 1 and r.tailchains == 0 and r.end_cycle == 44


def test_tail_chained_handler_inside_another_is_not_a_second_preemption():
    irqs = {"low": (20, 3, 0, 30), "x": (21, 1, 0, 5), "y": (22, 1, 0, 5)}
    r = run(irqs, [(0, "low"), (15, "x"), (20, "y")])
    assert starts(r) == [(12, "low"), (27, "x"), (38, "y")] and (r.preemptions, r.tailchains) == (1, 1)


def test_subpriority_and_vector_only_set_the_order():
    irqs = {"a": (19, 1, 2, 10), "b": (18, 1, 0, 2), "c": (17, 1, 1, 2), "d": (16, 1, 1, 2)}
    r = run(irqs, [(0, "a"), (3, "c"), (4, "d"), (5, "b")], entry_cycles=2, tailchain_cycles=6)
    assert starts(r) == [(2, "a"), (18, "b"), (26, "d"), (34, "c")]
    assert r.preemptions == 0 and r.tailchains == 3


def test_late_arrival_takes_over_until_the_window_closes():
    irqs = {"low": (20, 4, 0, 5), "high": (21, 0, 0, 5)}
    r = run(irqs, [(0, "low"), (9, "high")], late_arrival_cycles=2)
    assert starts(r) == [(12, "high"), (23, "low")] and r.late_arrivals == 1 and r.preemptions == 0
    r = run(irqs, [(0, "low"), (10, "high")], late_arrival_cycles=2)
    assert starts(r) == [(12, "low"), (24, "high")] and r.late_arrivals == 0 and r.preemptions == 1
    assert starts(run(irqs, [(0, "low"), (11, "high")]))[0] == (12, "high")
    assert starts(run({"a": (20, 1, 1, 5), "b": (21, 1, 0, 5)}, [(0, "a"), (3, "b")]))[0] == (12, "a")


def test_every_request_is_measured_not_only_the_first():
    r = run({"a": (16, 1, 0, 5), "long": (17, 1, 0, 100)}, [(0, "a"), (50, "long"), (70, "a")])
    assert [s.latency for s in r.services if s.irq == "a"] == [12, 98] and r.max_latency["a"] == 98
    assert r.first_service["a"] == 12


def test_requests_that_wait_together_are_served_once():
    r = run({"a": (16, 1, 0, 5), "long": (17, 1, 0, 100)}, [(0, "long"), (20, "a"), (30, "a"), (40, "a"), (114, "a")])
    assert [s for s in r.services if s.irq == "a"] == [Service("a", 20, 118, 123, 4, 98)] and r.merged_requests == 3
    r = run({"a": (16, 1, 0, 5)}, [(0, "a"), (13, "a")])  # a request during its own handler is served afterwards
    assert starts(r) == [(12, "a"), (23, "a")] and r.merged_requests == 0


def test_return_is_abandoned_for_a_new_interrupt():
    irqs = {"low": (20, 3, 0, 30), "mid": (21, 2, 0, 4), "high": (22, 0, 0, 4), "same": (23, 3, 0, 4)}
    r = run(irqs, [(0, "low"), (44, "same")])  # low ends at 42 and would be back in the main program at 54
    assert starts(r)[1] == (50, "same") and r.end_cycle == 66
    r = run(irqs, [(0, "low"), (15, "mid"), (33, "high")])  # mid ends at 31
    assert starts(r)[2] == (39, "high") and ends(r)[2] == (82, "low")
    r = run(irqs, [(0, "low"), (15, "mid"), (33, "same")])  # not urgent enough to stop low from continuing
    assert ends(r)[1] == (70, "low") and starts(r)[2] == (76, "same")


def cycle_by_cycle(irqs, arrivals, entry, tail, back, window):
    """The same rules, written as a machine that counts down one cycle at a time."""
    waiting, stack, log = {}, [], []
    mode, count, target = "main", 0, None
    for now in range(100000):
        for cycle, name in arrivals:
            if cycle == now:
                waiting.setdefault(name, now)
        level = irqs[stack[-1][0]][1] if stack else 999
        order = sorted(waiting, key=lambda n: irqs[n][1:3] + irqs[n][:1])
        best = order[0] if order and irqs[order[0]][1] < level else None
        if mode == "entry":
            if irqs[order[0]][1] < irqs[target][1] and count > window:
                target = order[0]
            if count == 0:
                log.append(("start", now, target, now - waiting.pop(target)))
                stack.append([target, irqs[target][3]])
                mode = "run"
                order = sorted(waiting, key=lambda n: irqs[n][1:3] + irqs[n][:1])
                best = order[0] if order and irqs[order[0]][1] < irqs[target][1] else None
        elif mode == "back" and count == 0:
            mode = "run" if stack else "main"
        elif mode == "back" and best:
            mode, count, target = "entry", tail, best
        if mode == "run" and stack[-1][1] == 0:
            log.append(("end", now, stack.pop()[0], None))
            level = irqs[stack[-1][0]][1] if stack else 999
            best = order[0] if order and irqs[order[0]][1] < level else None
            mode, count, target = ("entry", tail, best) if best else ("back", back, None)
        elif mode == "run" and best or mode == "main" and best:
            mode, count, target = "entry", entry, best
        elif mode == "main" and all(c <= now for c, _ in arrivals):
            return log, now
        if mode == "run":
            stack[-1][1] -= 1
        else:
            count -= 1


def test_against_a_cycle_by_cycle_machine():
    rng = random.Random(116)
    for _ in range(1500):
        irqs = {n: (16 + i, rng.randrange(4), rng.randrange(3), rng.randint(1, 25)) for i, n in enumerate("abcde")}
        arrivals = [(rng.randrange(150), rng.choice("abcde")) for _ in range(rng.randint(1, 14))]
        entry, tail, back = rng.randint(1, 14), rng.randint(1, 8), rng.randint(1, 14)
        window = rng.choice([0, 0, 2, 5])
        r = run(irqs, arrivals, entry_cycles=entry, tailchain_cycles=tail, return_cycles=back, late_arrival_cycles=window or None)
        log, end = cycle_by_cycle(irqs, arrivals, entry, tail, back, window)
        mine = [("start", t["cycle"], t["irq"], t["latency"]) if t["event"] == "handler_start" else ("end", t["cycle"], t["irq"], None)
                for t in r.trace if t["event"].startswith("handler")]
        assert mine == log and r.end_cycle == end
        # The time line adds up: each handler gets exactly its cycles, and nothing overlaps.
        for name in irqs:
            ran = sum(s["end"] - s["start"] for s in r.segments if s["doing"] == "handler" and s["irq"] == name)
            assert ran == irqs[name][3] * sum(s.irq == name for s in r.services)
        assert all(a["end"] <= b["start"] for a, b in zip(r.segments, r.segments[1:])) and r.segments[-1]["end"] == end
        assert sum(s.requests for s in r.services) == len(arrivals) == len(r.services) + r.merged_requests


def test_bad_settings_are_refused():
    good = {"a": (16, 1, 0, 5)}
    for values, message in (((16, 1, 0, 0), "handler_cycles"), ((16, 1, 0, -5), "handler_cycles"), ((16, 1, 0, 2.5), "handler_cycles"),
                            ((16, -1, 0, 5), "preempt_priority"), ((16, 1, -1, 5), "subpriority"), ((0, 1, 0, 5), "vector")):
        with pytest.raises(ValueError, match=message):
            run({"a": values}, [(0, "a")])
    with pytest.raises(ValueError, match="unique"):
        run({**good, "b": (16, 2, 0, 5)}, [])
    for cycle in (-1, 0.5, float("nan")):
        with pytest.raises(ValueError, match="arrival cycle"):
            run(good, [(cycle, "a")])
    with pytest.raises(ValueError, match="unknown interrupt"):
        run(good, [(0, "b")])
    for name in ("entry_cycles", "tailchain_cycles", "return_cycles"):
        with pytest.raises(ValueError, match=name):
            run(good, [(0, "a")], **{name: 0})
    with pytest.raises(ValueError, match="late_arrival_cycles"):
        run(good, [(0, "a")], late_arrival_cycles=-1)
    with pytest.raises(ValueError, match="listed as"):
        simulate(NVICConfig({"x": IRQ("a", 16, 1, 0, 5)}, []))
    assert run(good, []).end_cycle == 0


def test_command_line(tmp_path):
    command = [sys.executable, "-m", "nvic_sim", "--output", str(tmp_path)]
    subprocess.run(command, check=True, capture_output=True)
    data = json.loads((tmp_path / "trace.json").read_text())
    assert data["latency_cycles"] == {"DMA": 12, "UART": 91, "ADC": 9, "TIMER": 38}
    assert data["longest_latency_cycles"] == 91
    assert data["interrupts"]["UART"] == {"requests": 2, "services": 2, "shortest_wait": 12, "longest_wait": 91}
    assert (tmp_path / "latency_timeline.png").read_bytes().startswith(b"\x89PNG")
    bad = tmp_path / "bad.json"
    bad.write_text('{"irqs": [], "arrivals": [], "entry": 3}')
    r = subprocess.run([*command, "--input", str(bad)], capture_output=True, text=True)
    assert r.returncode == 2 and "Traceback" not in r.stderr
