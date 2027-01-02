# Model and design method

## Plants

The example is a synthetic actuator with a gain of one and two lightly damped resonances at 30 and 110 rad/s. Its gain and both frequencies may differ by 10%, and both damping values by 20%. The design uses the nominal plant and all 32 combinations of extreme values.

## Controller

```text
C(s) = K (s + z) / (s (s + p))
```

`scipy.optimize.differential_evolution` searches the low-frequency slope `K z / p`, the zero `z` and the pole `p` on logarithmic scales. The ranges scale with the target and reach far beyond both resonances. If the result lies at an end of a range, the summary says so. A zero far above all other frequencies, as in the example, has no effect; the controller then does not need it.

## What is judged

For each plant the open loop is calculated on 250 logarithmic steps plus 81 steps around each resonance. From it come crossover, phase margin, gain margin and sensitivity peak. Three weighted limits are combined into one number, which is below one when all are kept:

- Error: below `1/|Ws|`, with `Ws = (s/Ms + a)/(s + 0.001 a)`, `Ms` the allowed peak and `a` 0.65 times the target bandwidth.
- Output: below `1/|Wt|`, which falls above five times the target.
- Control effort: below 33 at all frequencies.

Unmet requirements are added as penalties. Stability is checked from the closed-loop poles of every plant.

## H-infinity scope

This is an H-infinity-style objective over a controller with three parameters, on sampled frequencies. It is **not** a Riccati-based synthesis, gives no bound between the samples, and proves no robust stability. For an open-source full workflow, `python-control` exposes `hinfsyn`, which requires Slycot ([python-control `hinfsyn`](https://python-control.readthedocs.io/en/latest/generated/control.hinfsyn.html), [Slycot](https://github.com/python-control/Slycot)).

## Speed against robustness

| Target (rad/s) | Settling time | Worst gain margin | Worst phase margin | Result |
|---|---|---|---|---|
| 1 | 5.0 s | 22 dB | 85° | all met |
| 2 | 2.3 s | 17 dB | 80° | all met |
| 4 | 1.1 s | 14 dB | 66° | all met |
| 6 | 1.4 s | 12 dB | 53° | requirements met, weighted limits not |
| 8 | 1.2 s | 10 dB | 45° | just misses phase margin and speed |

Above about 5 rad/s the step overshoots more, and settling no longer gets faster. These figures belong to this synthetic example and are no general recommendation.
