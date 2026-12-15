from __future__ import annotations
from dataclasses import dataclass,field

@dataclass(frozen=True)
class IRQ:
    name:str
    vector:int
    preempt_priority:int
    subpriority:int
    handler_cycles:int

@dataclass(frozen=True)
class Arrival:
    cycle:int
    irq:str

@dataclass
class NVICConfig:
    irqs:dict[str,IRQ]
    arrivals:list[Arrival]
    entry_cycles:int=12
    tailchain_cycles:int=6
    return_cycles:int=12
    late_arrival_cycles:int|None=None

@dataclass
class RunResult:
    trace:list[dict]=field(default_factory=list)
    first_service:dict[str,int]=field(default_factory=dict)
    max_latency:dict[str,int]=field(default_factory=dict)
    preemptions:int=0
    tailchains:int=0
    late_arrivals:int=0
    end_cycle:int=0

def simulate(config:NVICConfig)->RunResult:
    if min(config.entry_cycles,config.tailchain_cycles,config.return_cycles)<0:raise ValueError('latencies cannot be negative')
    for a in config.arrivals:
        if a.cycle<0 or a.irq not in config.irqs:raise ValueError('arrival has invalid cycle or IRQ')
    if len({i.vector for i in config.irqs.values()})!=len(config.irqs):raise ValueError('IRQ vectors must be unique')
    pending=[];stack=[];result=RunResult();events=sorted(enumerate(config.arrivals),key=lambda z:(z[1].cycle,z[0]));event_i=0
    # phase: thread, entry, handler, return. entry_target is not removed from pending until vectoring completes.
    phase='thread';remain=0;target=None;entry_kind='entry';now=0;service_started=set()
    def key(name):
        q=config.irqs[name];return(q.preempt_priority,q.subpriority,q.vector)
    def choose(eligible=None):
        c=[n for n in pending if eligible is None or eligible(n)]
        return min(c,key=key) if c else None
    def start_entry(name,kind):
        nonlocal phase,remain,target,entry_kind
        phase='entry';target=name;entry_kind=kind
        remain=max(0,(config.tailchain_cycles if kind=='tailchain' else config.entry_cycles)-1)
        if kind=='tailchain':result.tailchains+=1
    while event_i<len(events) or pending or stack or phase!='thread':
        # A cycle boundary observes all IRQ arrivals before advancing the current phase.
        while event_i<len(events) and events[event_i][1].cycle==now:
            a=events[event_i][1]
            pending.append(a.irq);result.trace.append({'cycle':now,'event':'arrival','irq':a.irq});event_i+=1
        if phase=='entry':
            eligible=choose(lambda n:config.irqs[n].preempt_priority<config.irqs[target].preempt_priority)
            if eligible is not None and (config.late_arrival_cycles is None or remain>config.late_arrival_cycles):
                result.trace.append({'cycle':now,'event':'late_arrival','from':target,'to':eligible});target=eligible;result.late_arrivals+=1
            remain-=1
            if remain<=0:
                pending.remove(target);q=config.irqs[target]
                if target not in service_started:
                    latency=now+1-next(a.cycle for a in config.arrivals if a.irq==target and a.cycle<=now+1 and (target not in result.first_service))
                    # Record first service at vector entry; latency includes entry cycles.
                    result.first_service[target]=now+1;result.max_latency[target]=latency;service_started.add(target)
                if stack and entry_kind=='preempt':result.preemptions+=1
                stack.append({'irq':target,'remaining':q.handler_cycles,'start':now+1});result.trace.append({'cycle':now+1,'event':'handler_start','irq':target,'kind':entry_kind});phase='handler'
        elif phase=='handler':
            active=stack[-1]['irq'];higher=choose(lambda n:config.irqs[n].preempt_priority<config.irqs[active].preempt_priority)
            if higher is not None:start_entry(higher,'preempt')
            else:
                stack[-1]['remaining']-=1;remain=stack[-1]['remaining']
                if remain<=0:
                    done=stack.pop();result.trace.append({'cycle':now+1,'event':'handler_end','irq':done['irq']})
                    if stack:
                        parent=stack[-1]['irq'];higher=choose(lambda n:config.irqs[n].preempt_priority<config.irqs[parent].preempt_priority)
                        if higher is not None:start_entry(higher,'tailchain')
                        else:phase='return';remain=config.return_cycles
                    else:
                        nxt=choose()
                        if nxt is not None:start_entry(nxt,'tailchain')
                        else:phase='return';remain=config.return_cycles
        elif phase=='return':
            remain-=1
            if remain<=0:
                if stack:phase='handler';remain=stack[-1]['remaining']
                else:
                    nxt=choose()
                    if nxt is not None:start_entry(nxt,'tailchain')
                    else:phase='thread'
        else:
            nxt=choose()
            if nxt is not None:start_entry(nxt,'entry')
            elif event_i>=len(events):break
        now+=1
        if now>10_000_000:raise RuntimeError('simulation exceeded cycle limit')
    result.end_cycle=now
    return result
