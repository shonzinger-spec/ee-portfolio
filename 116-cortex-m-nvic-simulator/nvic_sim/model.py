from __future__ import annotations

from dataclasses import asdict, dataclass, field


@dataclass(frozen=True)
class IRQ:
    name: str
    vector: int
    preempt_priority: int  # a lower number is more urgent
    subpriority: int
    handler_cycles: int


@dataclass(frozen=True)
class Arrival:
    cycle: int
    irq: str


@dataclass
class NVICConfig:
    irqs: dict[str, IRQ]
    arrivals: list[Arrival]
    entry_cycles: int = 12
    tailchain_cycles: int = 6
    return_cycles: int = 12
    late_arrival_cycles: int | None = None  # an entry closer to its end than this can no longer be redirected


@dataclass(frozen=True)
class Service:
    """One run of a handler. Requests that came while the first was waiting are served by the same run."""
    irq: str
    requested: int
    started: int
    ended: int
    requests: int
    latency: int


@dataclass
class RunResult:
    trace: list[dict] = field(default_factory=list)
    services: list[Service] = field(default_factory=list)
    segments: list[dict] = field(default_factory=list)  # what the processor does, without gaps except for idle time
    first_service: dict[str, int] = field(default_factory=dict)
    max_latency: dict[str, int] = field(default_factory=dict)
    preemptions: int = 0
    tailchains: int = 0
    late_arrivals: int = 0
    merged_requests: int = 0
    end_cycle: int = 0


def _whole(value: object, name: str, least: int) -> None:
    if isinstance(value, bool) or not isinstance(value, int) or value < least:
        raise ValueError(f"{name} must be a whole number of at least {least}")


def validate(config: NVICConfig) -> None:
    _whole(config.entry_cycles, "entry_cycles", 1)
    _whole(config.tailchain_cycles, "tailchain_cycles", 1)
    _whole(config.return_cycles, "return_cycles", 1)
    if config.late_arrival_cycles is not None:
        _whole(config.late_arrival_cycles, "late_arrival_cycles", 0)
    for name, irq in config.irqs.items():
        if name != irq.name:
            raise ValueError(f"interrupt {irq.name} is listed as {name}")
        _whole(irq.vector, f"{name}: vector", 1)
        _whole(irq.preempt_priority, f"{name}: preempt_priority", 0)
        _whole(irq.subpriority, f"{name}: subpriority", 0)
        _whole(irq.handler_cycles, f"{name}: handler_cycles", 1)
    if len({i.vector for i in config.irqs.values()}) != len(config.irqs):
        raise ValueError("vectors must be unique")
    for arrival in config.arrivals:
        _whole(arrival.cycle, "arrival cycle", 0)
        if arrival.irq not in config.irqs:
            raise ValueError(f"unknown interrupt {arrival.irq}")


def simulate(config: NVICConfig) -> RunResult:
    """Jump from event to event. At one cycle, requests are seen first, then whatever ends at that cycle."""
    validate(config)
    irqs, result = config.irqs, RunResult()
    arrivals = sorted(config.arrivals, key=lambda a: a.cycle)
    pending: dict[str, list[int]] = {}  # one pending bit per interrupt: first request, number of requests
    stack: list[dict] = []  # handlers that have started and not ended, innermost last
    phase, until, began = "idle", 0, 0  # what the processor does, when that ends, when it began
    owner: str | None = None  # the interrupt this is for; None while returning to the main program
    kind = ""
    now = upcoming = 0
    window = config.late_arrival_cycles or 0

    def urgency(name: str) -> tuple[int, int, int]:
        return irqs[name].preempt_priority, irqs[name].subpriority, irqs[name].vector

    def most_urgent(above: str | None = None) -> str | None:
        """Most urgent waiting interrupt, if it may interrupt `above`. Subpriority never interrupts."""
        waiting = [n for n in pending if above is None or irqs[n].preempt_priority < irqs[above].preempt_priority]
        return min(waiting, key=urgency) if waiting else None

    def log(event: str, **more) -> None:
        result.trace.append({"cycle": now, "event": event, **more})

    def begin(new_phase: str, length: int, irq: str | None) -> None:
        nonlocal phase, until, began, owner
        if phase != "idle" and now > began:
            result.segments.append({"start": began, "end": now, "doing": phase, "irq": owner})
        phase, until, began, owner = new_phase, now + length, now, irq

    def enter(name: str, how: str) -> None:
        nonlocal kind
        begin("entry", config.entry_cycles if how in ("entry", "preempt") else config.tailchain_cycles, name)
        kind = how
        result.tailchains += how == "tailchain"

    while True:
        while upcoming < len(arrivals) and arrivals[upcoming].cycle == now:
            name = arrivals[upcoming].irq
            upcoming += 1
            if name in pending:
                pending[name][1] += 1
                result.merged_requests += 1
                log("arrival", irq=name, merged=True)
            else:
                pending[name] = [now, 1]
                log("arrival", irq=name)

        if phase == "entry":
            better = most_urgent(owner)
            if better is not None and until - now > window:
                log("late_arrival", **{"from": owner, "to": better})
                result.late_arrivals += 1
                owner = better
            if now == until:
                requested, requests = pending.pop(owner)
                name, wait = owner, now - requested
                begin("handler", irqs[name].handler_cycles, name)
                result.preemptions += kind == "preempt"
                result.first_service.setdefault(name, now)
                result.max_latency[name] = max(result.max_latency.get(name, 0), wait)
                stack.append({"irq": name, "left": 0, "requested": requested, "requests": requests, "started": now})
                log("handler_start", irq=name, kind=kind, latency=wait)
        elif phase == "return":
            better = most_urgent(stack[-1]["irq"] if stack else None)
            if now == until:
                begin("handler" if stack else "idle", stack[-1]["left"] if stack else 0, owner)
            elif better is not None:  # the saved registers are still in place, so this is as quick as a tail-chain
                enter(better, "return_abandoned")
        if phase == "handler":
            outer = stack[-2]["irq"] if len(stack) > 1 else None
            if now == until:
                done = stack.pop()
                log("handler_end", irq=done["irq"])
                result.services.append(Service(done["irq"], done["requested"], done["started"], now, done["requests"],
                                               done["started"] - done["requested"]))
                following = most_urgent(outer)
                if following is not None:
                    enter(following, "tailchain")
                else:
                    begin("return", config.return_cycles, outer)
            else:
                better = most_urgent(stack[-1]["irq"])
                if better is not None:
                    stack[-1]["left"] = until - now
                    enter(better, "preempt")
        if phase == "idle":
            if pending:
                enter(most_urgent(), "entry")
            elif upcoming == len(arrivals):
                break
        ahead = [arrivals[upcoming].cycle] if upcoming < len(arrivals) else []
        now = min(ahead + ([until] if phase != "idle" else []))
    result.end_cycle = now
    return result


def summary(config: NVICConfig, result: RunResult) -> dict:
    """Totals, and for each interrupt how often it was served and how long it waited."""
    table = {}
    for name in config.irqs:
        waits = [s.latency for s in result.services if s.irq == name]
        if waits:
            table[name] = {"requests": sum(s.requests for s in result.services if s.irq == name), "services": len(waits),
                           "shortest_wait": min(waits), "longest_wait": max(waits)}
    return {"first_service_cycle": result.first_service, "latency_cycles": result.max_latency,
            "longest_latency_cycles": max(result.max_latency.values(), default=0), "interrupts": table,
            "preemptions": result.preemptions, "tailchains": result.tailchains, "late_arrivals": result.late_arrivals,
            "merged_requests": result.merged_requests, "end_cycle": result.end_cycle}


def as_dict(config: NVICConfig, result: RunResult) -> dict:
    return {**summary(config, result), "trace": result.trace, "services": [asdict(s) for s in result.services], "segments": result.segments}
