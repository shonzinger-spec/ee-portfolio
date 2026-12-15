from nvic_sim.model import Arrival,IRQ,NVICConfig,simulate

def source(name,vec,pre,sub,dur):return IRQ(name,vec,pre,sub,dur)

def test_higher_group_priority_preempts_active_isr():
 c=NVICConfig({'low':source('low',20,3,0,30),'high':source('high',5,0,0,4)},[Arrival(0,'low'),Arrival(5,'high')],entry_cycles=3,tailchain_cycles=2,return_cycles=2)
 r=simulate(c);starts=[(x['cycle'],x['irq']) for x in r.trace if x['event']=='handler_start']
 assert starts[:2]==[(3,'low'),(8,'high')]
 assert r.preemptions==1 and r.max_latency['high']==3

def test_equal_preemption_group_subpriority_does_not_preempt():
 c=NVICConfig({'a':source('a',4,1,2,10),'b':source('b',3,1,0,2)},[Arrival(0,'a'),Arrival(2,'b')],entry_cycles=2,tailchain_cycles=1,return_cycles=1)
 r=simulate(c);starts=[x for x in r.trace if x['event']=='handler_start']
 assert [x['irq'] for x in starts]==['a','b']
 assert starts[1]['cycle']>starts[0]['cycle']+10 and r.preemptions==0 and r.tailchains==1

def test_late_arrival_replaces_entry_vector_and_then_tailchains():
 c=NVICConfig({'late':source('late',20,4,0,2),'early':source('early',7,0,0,2)},[Arrival(0,'late'),Arrival(2,'early')],entry_cycles=6,tailchain_cycles=2,return_cycles=1)
 r=simulate(c);starts=[x for x in r.trace if x['event']=='handler_start']
 assert starts[0]['irq']=='early' and starts[0]['cycle']==6
 assert starts[1]['irq']=='late' and r.late_arrivals==1 and r.tailchains==1

def test_invalid_events_rejected():
 c=NVICConfig({'a':source('a',1,0,0,1)},[Arrival(-1,'a')])
 try:simulate(c)
 except ValueError:return
 assert False
