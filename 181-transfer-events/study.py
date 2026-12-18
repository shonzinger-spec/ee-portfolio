"""Backup transfer event timeline. Run without -O to keep the numerical checks enabled."""

import json
import numpy as np

rng = np.random.default_rng(181)
data = dict(
    axis="Time (s)",
    unit="kW",
    names=["Served", "Requested"],
    parameter="Scenario",
    source="study.py",
    cases={},
    metrics={},
)


def record(label, x, *ys, **metrics):
    assert len(ys) == len(data["names"]) and np.all(np.diff(x) > 0)
    series = np.array([x, *ys], float)
    assert np.isfinite(series).all()
    indices = np.linspace(0, len(x) - 1, min(len(x), 900), dtype=int)
    data["cases"][label] = series[:, indices].tolist()
    data["metrics"][label] = {key: float(value) for key, value in metrics.items()}


import simpy

for delay in [14, 6, 25]:
    env = simpy.Environment()
    sources = {"line"}
    rows = []

    def events():
        yield env.timeout(5)
        sources.remove("line")
        sources.add("battery")
        yield env.timeout(10)
        sources.discard("battery")
        yield env.timeout(20)
        sources.add("line")

    def pickup():
        yield env.timeout(5 + delay)
        sources.add("generator")

    def sample():
        while True:
            rows.append((env.now, 500 * bool(sources)))
            yield env.timeout(0.25)

    for f in [events, pickup, sample]:
        env.process(f())
    env.run(until=40)
    t, p = np.array(rows).T
    lost = sum(p == 0) * 0.25
    assert lost == max(0, delay - 10)
    record(
        f"{delay} s pickup",
        t,
        p,
        t * 0 + 500,
        outage_s=lost,
        unserved_kWh=lost * 500 / 3600,
    )

if __name__ == "__main__":
    print(json.dumps(data, allow_nan=False))
