"""Read numeric series directly from project plotting code before rasterization."""

import os
import runpy
import sys
import subprocess
from unittest.mock import patch
import matplotlib

matplotlib.use("Agg")
from matplotlib.figure import Figure
import numpy as np
from export import project, save

# axis number, selected line numbers, x axis, y unit, labels
PICKS = {
    "12": (1, [0], "Time (ms)", "rpm", "Engine speed"),
    "25": (2, [0, 1], "Time (ms)", "V", "Input|Output"),
    "96": (0, [1, 2], "Sample", "bar", "Channel A|Channel B"),
    "100": (1, [0, 1], "Time (s)", "mm", "X|Y"),
    "118": (0, [1, 2], "Update", "µV", "True offset|Estimate"),
    "136": (0, [0, 1], "Time (s)", "counts", "Pressure A|Pressure B"),
    "142": (1, [0, 1], "Sample", "a.u.", "True response|Identified"),
    "150": (0, [0, 1], "Time (s)", "a.u.", "State x|State y"),
    "164": (0, [0, 1], "Time (s)", "MW", "Train 1|Train 2"),
    "166": (0, [0, 1], "Time (s)", "A", "Train 1|Train 2"),
    "168": (0, [0, 1], "Time (s)", "kW", "Demand|Battery"),
    "172": (1, [0, 1], "Time (s)", "kW", "Reference|Export"),
    "174": (1, [0, 1], "Time (h)", "kW", "Charge at once|Scheduled"),
    "176": (0, [0, 1], "Time (s)", "Hz", None),
    "178": (2, [0], "Gate resistance (Ω)", "V", "Peak Vds"),
    "182": (0, [1, 2], "Time (h)", "kW", "Predictive|Baseline"),
    "192": (0, [0, 1], "Time (s)", "pu", "Controlled flux|Rod held"),
    "194": (1, [0], "Time (h)", "V", "Bus voltage"),
    "196": (0, [0, 1], "Time (ms)", "counts", "Pressure 0|Pressure 1"),
}


def capture(fig, *args, **kwargs):
    a, indices, xlabel, unit, names = PICKS[key]
    if key == "96" and fig.axes[0].lines[0].get_label() == "synthetic process pressure":
        return
    series = [l for l in fig.axes[a].lines if len(l.get_xdata()) > 2]
    lines = [series[i] for i in indices]
    if not names:
        names = "|".join(line.get_label() for line in lines)
    x = lines[0].get_xdata()
    assert all(np.array_equal(line.get_xdata(), x) for line in lines)
    print(
        key,
        fig.axes[a].get_ylabel(),
        [line.get_label() for line in lines],
        len(x),
        flush=True,
    )
    # Repeated event timestamps use the final sample at the transition.
    if key == "192":
        x = np.round(x, 10)
    assert np.all(np.diff(x) >= 0)
    keep = np.r_[np.diff(x) > 0, True]
    save(
        key,
        xlabel,
        unit,
        names,
        {
            "Reference": [np.asarray(x)[keep]]
            + [np.asarray(line.get_ydata())[keep] for line in lines]
        },
        "scripts/plot_results.py",
    )


if len(sys.argv) == 1:
    for k in PICKS:
        subprocess.run([sys.executable, __file__, k], check=True)
else:
    key = sys.argv[1]
    os.chdir(project(key))
    sys.path.insert(0, str(project(key)))
    with patch.object(Figure, "savefig", capture):
        runpy.run_path("scripts/plot_results.py", run_name="__main__")
