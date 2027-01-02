"""Spatial slices and discrete sweeps. Independent coordinate is shown below each plot."""

import csv, json, sys
import numpy as np
from export import project, save

for k in ["63", "68", "69", "93", "102", "141"]:
    sys.path.insert(0, str(project(k)))
from scfault import build_sequence_zbus, three_phase, slg
from busway.model import simulate
from hvdc import line_loss
from modbus_tcp import TrafficConfig, generate_traffic
from interconnect.solver import Conductor, CrossSection, Layer, extract
from main import build_context

match = json.loads((project("28") / "results/match.json").read_text())["matching"]
with (project("28") / "results/sweep.csv").open() as stream:
    sweep = np.array(list(csv.reader(stream))[1:], float)
save(
    "28",
    "Frequency (GHz)",
    "|Γ|",
    "Reflection",
    {
        ", then ".join(
            f"{place} {'L' if s[place]['type'] == 'inductor' else 'C'}"
            for place in s["topology"].split("_then_")
        ): [sweep[:, 0], sweep[:, i + 1]]
        for i, s in enumerate(match["solutions"])
    },
    "results/sweep.csv",
    "Parts from the load",
)
nets = build_sequence_zbus()
names, z1 = nets[1]
factors = np.linspace(0.95, 1.10, 31)
save(
    "63",
    "Voltage factor",
    "kA",
    "Three phase|Line to ground",
    {
        name: [
            factors,
            [three_phase(z1, k, c=c) / 1000 for c in factors],
            [slg(z1, nets[2][1], nets[0][1], k, c=c) / 1000 for c in factors],
        ]
        for k, name in enumerate(names)
    },
    "scfault/fault.py",
    "Bus",
)
t, temps, _ = simulate()
save(
    "68",
    "Time (s)",
    "°C",
    "Hottest node|Coldest node",
    {"Busway": [t, np.max(temps, axis=1), np.min(temps, axis=1)]},
    "busway/model.py",
)
areas = np.arange(10, 401, 5)
save(
    "69",
    "Copper area (mm²)",
    "kW",
    "48 V|380 V",
    {
        f"{mw} MW": [areas]
        + [
            [line_loss(mw * 1e6, bus, 50, a) / 1000 for a in areas]
            for bus in ["48vdc", "380vdc"]
        ]
        for mw in [1, 0.1, 0.5, 5, 10]
    },
    "main.py",
    "IT load",
)
for k, file, x, y, z, unit in [
    ("70", "output/surface_profile.csv", "y_m", "x_m", "surface_potential_v", "V"),
    ("216", "artifacts/coverage_grid.csv", "x_m", "y_m", "signal_dbm", "dBm"),
]:
    with (project(k) / file).open() as f:
        rows = list(csv.DictReader(f))
    cases = {}
    for position in sorted({float(r[y]) for r in rows}):
        points = sorted(
            (float(r[x]), float(r[z])) for r in rows if float(r[y]) == position
        )
        cases[f"{position:g} m"] = list(zip(*points))
    save(
        k,
        x[0] + " (m)",
        unit,
        "Surface voltage" if k == "70" else "Signal",
        cases,
        file,
        y[0] + " position",
    )
traffic = generate_traffic(TrafficConfig())
save(
    "93",
    "Frame index",
    "frames",
    "Cumulative faults",
    {
        "Synthetic capture": [
            np.arange(len(traffic.labels)),
            np.cumsum(
                [
                    v not in ("valid", "valid_exception", "ok_exception")
                    for v in traffic.labels
                ]
            ),
        ]
    },
    "main.py",
)
# Same two-conductor cross section as tests/test_solver.py. Sweep the uniform permittivity.
er = np.linspace(1, 5, 21)
cs = [
    extract(
        CrossSection(
            4.0,
            2.0,
            0.1,
            (Layer(0, 2.0, e),),
            (Conductor("A", 1.2, 1.6, 0.8, 1.0), Conductor("B", 2.0, 2.4, 0.8, 1.0)),
        )
    ).capacitance_f_per_m
    * 1e12
    for e in er
]
save(
    "102",
    "Relative permittivity",
    "pF/m",
    "C11|−C12",
    {"Dielectric sweep": [er, [c[0, 0] for c in cs], [-c[0, 1] for c in cs]]},
    "interconnect/solver.py",
)
p = next((project("104") / "output").glob("*.json"))
clock = json.loads(p.read_text())
arrival, simple = clock["sink_arrival_ps"], clock["simple_tree"]["sink_arrival_ps"]
sinks = sorted(int(n[1:]) for n in arrival)
save(
    "104",
    "Sink number",
    "ps",
    "Simple tree|Balanced tree",
    {"Arrival": [sinks, *[[tree["S" + str(i)] for i in sinks] for tree in (simple, arrival)]]},
    str(p.relative_to(project("104"))),
)
with (project("122") / "output/residuals.csv").open() as f:
    v = [float(r["normalized_residual"]) for r in csv.DictReader(f)]
save(
    "122",
    "Measurement index",
    "a.u.",
    "Normalized residual",
    {"Estimate": [range(len(v)), v]},
    "output/residuals.csv",
)
ctx = build_context()
raw = ctx.ct.pixel_intensity
filtered = ctx.ct_enhanced.smoothed_intensity
save(
    "141",
    "Column (px)",
    "HU",
    "Synthetic CT|Smoothed",
    {
        str(i): [range(raw.shape[1]), raw[i], filtered[i]]
        for i in range(0, len(raw), 16)
    },
    "main.py",
    "Slice row",
)
