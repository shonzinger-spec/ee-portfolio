"""Build the site index and compact oscilloscope previews from exported runs."""

import json
import re
import sys
from PIL import Image, ImageDraw, ImageFont
from export import ROOT, OUT

SITE = OUT.parent
MOTION = SITE / "motion"
MOTION.mkdir(exist_ok=True)
colors = ["#5ce3de", "#ffbb74"]
ink = "#eef6ff"
quiet = "#9eb8cc"
bg = "#0b2134"


def font(size, bold=False):
    for face in (
        ("Arial Bold.ttf", "LiberationSans-Bold.ttf", "DejaVuSans-Bold.ttf")
        if bold
        else ("Arial.ttf", "LiberationSans-Regular.ttf", "DejaVuSans.ttf")
    ):
        try:
            return ImageFont.truetype(face, size)
        except OSError:
            pass
    return ImageFont.load_default(size=size)


title = font(23, True)
small = font(17)
label = font(18, True)


def render(key, name, data):
    case, arrays = next(iter(data["cases"].items()))
    x, *series = arrays
    low = min(map(min, series))
    high = max(map(max, series))
    assert high > low, key
    step = data["unit"] == "code" or key in (
        "12",
        "60",
        "77",
        "91",
        "93",
        "100",
        "116",
        "168",
    )
    left, right, top, bottom = 94, 734, 83, 277

    def px(v):
        return round(left + (right - left) * (v - x[0]) / (x[-1] - x[0]))

    def py(v):
        return round(bottom - (bottom - top) * (v - low) / (high - low))

    base = Image.new("RGB", (760, 340), bg)
    pen = ImageDraw.Draw(base)
    pen.text((24, 16), key.rstrip("v") + "   /   " + name, font=title, fill=ink)
    info = case if len(data["cases"]) > 1 else "Simulation"
    if pen.textlength(name, font=title) + pen.textlength(info, font=small) > 575:
        info = "Simulation"
    pen.text((734, 20), info, font=small, fill=quiet, anchor="ra")
    assert (
        pen.textlength(key.rstrip("v") + "   /   " + name, font=title)
        + pen.textlength(info, font=small)
        < 700
    ), (key, info)
    for i in range(11):
        u = left + (right - left) * i / 10
        pen.line((u, top, u, bottom), fill="#213d53")
    for i in range(5):
        y = top + (bottom - top) * i / 4
        pen.line((left, y, right, y), fill="#29465b")
        if i % 2 == 0:
            v = high - (high - low) * i / 4
            pen.text((left - 10, y), f"{v:.4g}", font=small, anchor="rm", fill=quiet)
    pen.text((left, 301), f"{x[0]:.6g}", font=small, fill=quiet)
    pen.text((right, 301), f"{x[-1]:.6g}", anchor="ra", font=small, fill=quiet)
    pen.text(
        ((left + right) / 2, 301), data["axis"], font=small, fill=quiet, anchor="ma"
    )
    pen.text((left, 51), data["unit"], font=label, fill=quiet)
    for i, ys in enumerate(series):
        pen.text(
            (left + 145 + i * 236, 51), data["names"][i], font=label, fill=colors[i]
        )
    bright = base.copy()
    for i, ys in enumerate(series):
        points = []
        for u, v in zip(x, ys):
            if step and points:
                points.append((px(u), points[-1][1]))
            points.append((px(u), py(v)))
        pen.line(points, fill=["#275862", "#634d41"][i], width=2)
        ImageDraw.Draw(bright).line(points, fill=colors[i], width=3, joint="curve")
    frames = []
    for frame in range(41):
        pos = left + round((right - left) * frame / 40)
        im = base.copy()
        im.paste(bright.crop((0, 0, pos + 1, 340)))
        ImageDraw.Draw(im).line((pos, top - 5, pos, bottom + 5), fill=ink, width=2)
        frames.append(im)
    frames[0].save(
        MOTION / (key + ".gif"),
        save_all=True,
        append_images=frames[1:],
        duration=[110] * 40 + [1100],
        loop=0,
        optimize=True,
    )


entries = []
for page in sorted((ROOT / "gallery").glob("*.md")):
    text = page.read_text()
    category = re.search("^# (.+)", text, re.M)[1]
    for folder, key, name in re.findall(
        r'href="\.\./([^/]+)/"><strong>(\d+) · ([^<]+)', text
    ):
        if folder == "16-volt-var":
            key = "16v"
        path = OUT / (key + ".json")
        if not path.exists():
            continue
        entries.append(dict(id=key, folder=folder, title=name, group=category))
        if (
            len(sys.argv) == 1
            or key in sys.argv[1:]
            or not (MOTION / (key + ".gif")).exists()
        ):
            render(key, name, json.loads(path.read_text()))
assert len(entries) == len(list(OUT.glob("*.json")))
(SITE / "index.json").write_text(
    json.dumps(entries, indent=2, ensure_ascii=False) + "\n"
)
