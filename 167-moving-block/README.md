# Moving-block braking distance

## In plain words

**How does a downhill section change when a following train begins to slow?**

1. Compare the following train’s position with a stationary leader.
2. Project a stop using the upcoming grade, speed and delay.
3. Mark the first threshold crossing and compare the remaining gap in both scenarios.

**[Explore the 3D model ↗](https://shonzinger.com/lab/#167)** · [Run data](../docs/data/167.json)

[![Moving-block braking distance](../docs/motion/167.gif)](https://shonzinger.com/lab/#167)

Distance to the lead vehicle is scaled to the initial gap. The orange bar shows the stopping envelope.

## Method

The follower starts at 20 m/s with a 390 m gap. Every 0.1 s the program copies its state and integrates a hypothetical stop. It includes one second of delay, one sample interval and a 12 m offset. A two-level synthetic deceleration curve changes at 12 m/s. The Hill case adds a −2% grade between 120 and 330 m.

The trace shows the gap and the projected distance including the offset. The first crossing latches a simulated intervention. The follower coasts for ten ticks and then decelerates. After the crossing, the projection still describes a newly delayed stop at each sample, so it can exceed the remaining gap during the response.

## What the test shows

On flat track the trigger occurred at 6.7 s and the final gap was 13.253 m. On the hill it occurred at 4.4 s and the gap was 12.106 m. A separate constant-deceleration case checked the projection against a 50 m analytic braking distance plus delay and offset.

## Run it

From this directory, run `bash run.sh` with Python 3 and a C11 compiler installed. The script builds in a temporary directory, runs the checks and writes `trace.json`. Each scenario stores the horizontal coordinates followed by the two plotted series.

## Limits

This offline teaching example uses invented parameters and identical plant and prediction models. It omits uncertainty, adhesion changes, communication faults, moving leaders and independent protection systems. It cannot establish safe separation or control real equipment.
