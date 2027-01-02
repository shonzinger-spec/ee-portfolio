"""Select like-unit channels from tracked runs. Column numbers are zero-based."""

import csv
import math
from collections import defaultdict
from export import project, save

specs = """
04 charge_log 0,2,3 s mV Cell 1|Cell 2
05 hil_trace 0,4,5 s A Phase A|Phase B
17 scenario_results 0,3 s °C Nominal cell
19 dispatch 0,1,3 h kW Load|Solar used
21 coordination_matrix 0,2,4 Current(A) s Primary|Backup
22 harmonic_matrix 0,1,2 Harmonic A Baseline|Filtered
23 terminal_waveforms 0,1,2 s A Terminal A|Terminal B
38 detection 0,1,2 s a.u. In phase|Quadrature
52 trace 0,4,5 s W Braking|Regenerated
54 trace 0,3,4 s A Actual|Target
58 trace 0,5,6 s N·m Baseline|Compensated
60 hvil_sim 0,2,3 µs edges Accepted|Rejected
62 dispatch 0,2,4 h °C Dry bulb|Wet bulb
66 transient 0,1 s Hz Frequency
74 mission_trace 0,4,5 days fraction True degradation|Estimate
76 power_trace 0,4,5 h W Solar|Load
78 mission_curve 0,5,6 years K Hot side|Cold side
80 trace 0,1,2 s V Secondary peak|Output
82 principal_plane 0,2 Angle(°) dB Array factor
88 adaptation_history 0,1 Iteration dB Training ACLR
106 leakage_sweep 0,5 Length(nm) log₁₀(A) Total leakage
108 vdd_sweep 0,1,2 Supply(V) V Hold|Read
124 timeseries 0,1 s Hz Frequency
126 relay_trace 0,2 s A Phase A
128 link_trace 0,1 s MW Transferred power
130 wave_trace 0,2,4 s kV Source A|Remote A
132 controller_trace 0,4 s index Synthetic BIS
138 wave_trace 0,3,4 s a.u. Proximal|Distal
140 envelopes 0,2,3 s a.u. Band 1|Band 2
144 nominal_step 0,1 s a.u. Nominal response
148 axis_trace 0,1,2 s m Reference|Position
152 impedance 0,1 log₁₀(Hz) log₁₀(Ω) Impedance
156 probe_history 0,1,2 s V/m Inside|Outside
158 optimization_history 0,1 Vias °C Junction proxy
160 reflection_analysis 0,1,2 s V Incident|Reflected
162 trajectory 0,4,5 s m/s Vehicle|Rim
204 delta_torque_profiles 1,8,9 s N·m Joint 1|Joint 2
221 response 0,1,2 Frequency(Hz) Q30 Input energy|Output energy
"""
for spec in specs.strip().splitlines():
    k, file, indices, axis, unit, names = spec.split(" ", 5)
    d = project(k)
    paths = sorted(d.rglob(file + ".csv"))
    assert paths, k
    runs = defaultdict(list)
    for path in paths:
        with path.open() as stream:
            reader = csv.reader(stream)
            next(reader)
            for row in reader:
                label = (
                    path.parent.name.replace("_", " ")
                    if len(paths) > 1
                    else "Reference"
                )
                if k == "204":
                    label = row[0].replace("_", " ")
                if k == "106":
                    label = row[1] + " K"
                point = tuple(float(row[int(i)]) for i in indices.split(","))
                if k == "106":
                    point = (point[0], math.log10(point[1]))  # spans seven decades
                if k == "152":
                    point = tuple(map(math.log10, point))  # peaks from 0.3 to 209 MHz
                if k == "22" and point[0] == 1:
                    continue
                if k == "76" and point[0] > 24:
                    continue  # show one readable day of the week-long run
                runs[label].append(point)
    if axis in ("s", "h", "µs", "years", "days"):
        axis = "Time (" + axis + ")"
    cases = {key: list(zip(*sorted(rows))) for key, rows in runs.items()}
    save(
        k,
        axis,
        unit,
        names,
        cases,
        str(paths[0].relative_to(d)) if len(paths) == 1 else "output/",
        "Temperature" if k == "106" else "Scenario",
    )
