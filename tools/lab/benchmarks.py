import os, sys, json, importlib, numpy as np
from pathlib import Path

root = Path(__file__).resolve().parents[2]
for k in "43 45 47 49 51 53 64".split():
    d = next(root.glob(k + "-*"))
    sys.path.insert(0, str(d))
    os.chdir(d)

    def save(axis, unit, names, cases):
        obj = dict(
            axis=axis,
            unit=unit,
            names=names.split(","),
            parameter="Scenario",
            source="main.py" if k != "64" else "inrush/__main__.py",
            cases={
                key: np.array(value, float).tolist() for key, value in cases.items()
            },
        )
        (root / "docs/data" / f"{k}.json").write_text(json.dumps(obj, allow_nan=False))

    def collect(_, *args):
        if k == "43":
            rows = args[0]["res"]
            save(
                "Transfer",
                "cycles",
                "Measured,Prediction",
                {
                    "Loopback": [
                        np.arange(1, len(rows) + 1),
                        [r["cycles"] for r in rows],
                        [16 * (r["div"] + 1) + 2 for r in rows],
                    ]
                },
            )
        if k == "45":
            save(
                "Clock",
                "DAC counts",
                "Amplitude",
                {"Sine": [np.arange(256), args[0][:256]]},
            )
        if k == "47":
            wins = np.array(args[0]).reshape(-1, 9)
            save(
                "Window",
                "pixel index",
                "Top left,Bottom right",
                {"Raster scan": [np.arange(len(wins)), wins[:, 0], wins[:, -1]]},
            )
        if k == "49":
            save(
                "Clock",
                "bit",
                "Serial output",
                {
                    f"{w} bits": [
                        np.arange(64),
                        list(f"{int(args[0][w]['GOLD'][0], 16):064b}"),
                    ]
                    for w in [16, 32, 64]
                },
            )
        if k == "51":
            save(
                "Cell",
                "V",
                "Initial,Balanced",
                {"100S": [np.arange(1, 101), *args[-2:]]},
            )
        if k == "53":
            t, out = args[-2:]
            idx = np.linspace(0, len(t) - 1, 900, dtype=int)
            save(
                "Time (s)",
                "rpm",
                "Motor,Reference",
                {
                    "Speed command": [
                        t[idx],
                        out["w_m"][idx] * 30 / np.pi,
                        out["w_ref"][idx] * 30 / np.pi,
                    ]
                },
            )

    if k == "64":
        tab = np.loadtxt("output/sweep.csv", skiprows=1, delimiter=",")
        save(
            "Closure angle (°)",
            "A",
            "Peak current",
            {
                f"Proxy {r}": tab[tab[:, 1] == r][:, [0, 2]].T
                for r in np.unique(tab[:, 1])
            },
        )
    else:
        sys.modules.pop("main", None)
        m = importlib.import_module("main")
        m._make_figure = collect
        assert m.run_checks()[-1]
    sys.path.pop(0)
