# Model and design method

The example plant is a synthetic unity-DC-gain actuator with two lightly damped flexible modes. The uncertainty set contains 13 cases: nominal, eight mode-frequency/gain corners, and four damping-only corners. The optimizer tunes the fixed controller family

```text
C(s) = K (s + z) / (s (s + p))
```

using `scipy.optimize.differential_evolution`. For every uncertainty case it evaluates the open-loop response on a logarithmic frequency grid; it estimates unity-gain and −180° crossings, peak sensitivity `|S|`, weighted `|S|`, weighted `|T|`, and a control-effort proxy. It penalizes constraint violations and minimizes the worst weighted norm proxy. It separately checks closed-loop characteristic roots for every enumerated case.

The weights are fixed in the source: a low-frequency sensitivity weight set from the target bandwidth, a high-frequency complementary-sensitivity rolloff weight, and a small control-effort weight. The step response is simulated for the nominal case. These values and the finite scenario set are teaching choices, not plant requirements.

## H-infinity scope

The implementation optimizes an H-infinity-style sampled-frequency objective over a restricted three-parameter controller family. It does **not** call a Riccati-based `hinfsyn` routine, synthesize a full-order dynamic compensator, compute a continuous-frequency norm bound, or prove robust stability under all plant uncertainty. The JSON field `constraints_met` covers only the explicitly declared finite-case constraints. The reported weighted norm is a grid maximum and is not required to be below one.

The environment has SciPy but not `python-control` or Slycot. SciPy provides the free numerical optimization and state-space tools used here. For an open-source full H-infinity workflow, `python-control` exposes `hinfsyn`; its documentation states the function requires Slycot's `sb10ad` routine ([python-control `hinfsyn`](https://python-control.readthedocs.io/en/latest/generated/control.hinfsyn.html), [Slycot](https://github.com/python-control/Slycot)).

## Example design tradeoff

The two resonant modes are at 30 and 110 rad/s. The example target bandwidth is set to 1 rad/s, well below the first flexible mode. A higher 8 rad/s target did not satisfy robust stability/margin checks for this PI-plus-rolloff family. The lower target and resulting performance must be judged as a limitation of this specific synthetic example, not as a general actuator design recommendation.
