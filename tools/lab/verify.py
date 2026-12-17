"""Check every trace, GIF and JS model using the corresponding Python source."""

import json, sys, subprocess
import numpy as np
from PIL import Image
from export import ROOT, OUT, project

sys.path.insert(0, str(project("82")))
sys.path.insert(0, str(project("86")))
sys.path.insert(0, str(project("01")))
from arraybeam.model import Config, sample_principal_plane
from fmcw.model import Config as Radar, Target, generate_dechirped_cube
from main import analog_transient


def js(expr):
    code = (
        'import {beam,shunt,radar} from "./docs/models.js"; console.log(JSON.stringify('
        + expr
        + "));"
    )
    return np.array(
        json.loads(
            subprocess.check_output(
                ["node", "--input-type=module", "-e", code], cwd=ROOT
            )
        )
    )


for angle, n in [(45, 64), (-23, 32), (0, 4), (75, 8)]:
    values = sample_principal_plane(Config(elements=n, steering_angle_deg=angle))
    angles, powers = np.array(values).T
    trace = js(f"beam({json.dumps(angles.tolist())},{angle},{n})")
    np.testing.assert_allclose(
        trace[1], 10 * np.log10(np.maximum(powers, 1e-12)), atol=1e-5
    )
for distance in [5, 25, 70]:
    cfg = Radar(noise_std=0, targets=(Target(distance, 8, 0.7), Target(52, -5, 0.45)))
    expected = np.array(generate_dechirped_cube(cfg)[0])
    trace = js(f"radar(Array.from({{length:512}},(_,i)=>i/12.8),{distance})")
    np.testing.assert_allclose(trace[1] + 1j * trace[2], expected, atol=1e-10)
d = analog_transient()
np.testing.assert_allclose(
    js("shunt([[], " + json.dumps(d["i"][::10].tolist()) + "],50)[1]"),
    1000 * d["vsh"][::10],
)
print("Three browser models agree with Python")
entries = json.loads((OUT.parent / "index.json").read_text())
assert (
    len(entries) == len(set(e["id"] for e in entries)) == len(list(OUT.glob("*.json")))
)
runs = 0
for entry in entries:
    id = entry["id"]
    data = json.loads((OUT / (id + ".json")).read_text())
    assert (ROOT / entry["folder"] / data["source"]).exists(), id
    for x, *ys in data["cases"].values():
        assert len(ys) == len(data["names"]) and np.all(np.diff(x) > 0), id
        assert np.all(np.isfinite(np.array([x, *ys]))), id
        runs += 1
    with Image.open(OUT.parent / "motion" / (id + ".gif")) as gif:
        assert gif.n_frames == 41 and gif.size == (760, 340)
        gif.seek(40)
        gif.load()
print(len(entries), "previews verified,", runs, "trace sets")
