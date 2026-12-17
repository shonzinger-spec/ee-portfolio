#!/usr/bin/env python3
"""Draw selected signals of a VCD file as a timing diagram (PNG).

    python3 tools/vcd_plot.py wave.vcd -o docs/img/waveform.png \\
        -s clk,reset,in_valid,phase_in:u,sin_q15:s,cos_q15:s --title "CORDIC sweep"

Signal names are matched from the right against the hierarchical name, so
`dut.count` and `count` both work (the shallowest match wins). A suffix draws
a bus as a stepped analog trace instead of hex labels: `:s` signed, `:u`
unsigned. --t0 / --t1 limit the window (in ns). Needs matplotlib only.
"""
import argparse
import re
import sys

UNIT = {'s': 1.0, 'ms': 1e-3, 'us': 1e-6, 'ns': 1e-9, 'ps': 1e-12, 'fs': 1e-15}
INK, BAD = '#1f4e79', '#c0392b'
ANALOG = ['#c0392b', '#1e8449', '#7d3c98', '#b9770e', '#117a8b', '#34495e']


def parse(path):
    scope, names, changes, tick, t = [], {}, {}, 1e-9, 0
    with open(path) as f:
        it = iter(f)
        for line in it:
            tok = line.split()
            if not tok:
                continue
            if tok[0] == '$timescale':
                buf = ' '.join(tok[1:])
                while '$end' not in buf:
                    buf += ' ' + next(it).strip()
                m = re.search(r'(\d+)\s*(fs|ps|ns|us|ms|s)', buf)
                tick = int(m.group(1)) * UNIT[m.group(2)]
            elif tok[0] == '$scope':
                scope.append(tok[2])
            elif tok[0] == '$upscope':
                scope.pop()
            elif tok[0] == '$var':
                names.setdefault('.'.join(scope + [tok[4]]), (tok[3], int(tok[2])))
            elif tok[0] == '$enddefinitions':
                break
        for line in it:
            line = line.strip()
            if not line or line[0] == '$':
                continue
            c = line[0]
            if c == '#':
                t = int(line[1:])
            elif c in '01xXzZ':
                changes.setdefault(line[1:], []).append((t, c.lower()))
            elif c in 'bBrR':
                v, vid = line[1:].split()
                changes.setdefault(vid, []).append((t, v.lower()))
    return tick, names, changes, t


def find(names, key):
    if key in names:
        return key
    hits = [n for n in names if n.endswith('.' + key)]
    if not hits:
        sys.exit(f'vcd_plot: no signal matches "{key}"')
    return min(hits, key=lambda n: (n.count('.'), n))


def segments(ch, t0, t1):
    """[(start, end, value)] covering t0..t1 from a change list."""
    segs, cur = [], None
    for t, v in ch:
        if t <= t0:
            cur = v
            continue
        if t >= t1:
            break
        segs.append([max(t0, segs[-1][1]) if segs else t0, t, cur])
        cur = v
    segs.append([segs[-1][1] if segs else t0, t1, cur])
    return [s for s in segs if s[1] > s[0]]


def bits(v, width):
    if v is None:
        return 'x' * width
    return v.rjust(width, '0' if v[0] in '01' else v[0])[-width:]


def to_int(v, width, signed):
    b = bits(v, width)
    if 'x' in b or 'z' in b:
        return None
    n = int(b, 2)
    return n - (1 << width) if signed and b[0] == '1' else n


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('vcd')
    ap.add_argument('-o', '--out', required=True)
    ap.add_argument('-s', '--signals', required=True, help='comma list, optional :s / :u suffix')
    ap.add_argument('--t0', type=float, default=None, help='window start, ns')
    ap.add_argument('--t1', type=float, default=None, help='window end, ns')
    ap.add_argument('--title', default='')
    ap.add_argument('--width', type=float, default=12.0)
    a = ap.parse_args()

    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt

    tick, names, changes, tend = parse(a.vcd)
    t0 = int(round(a.t0 * 1e-9 / tick)) if a.t0 is not None else 0
    t1 = int(round(a.t1 * 1e-9 / tick)) if a.t1 is not None else tend
    if t1 <= t0:
        sys.exit('vcd_plot: empty time window')
    span = (t1 - t0) * tick
    unit = 'ns' if span < 20e-6 else ('us' if span < 20e-3 else 'ms')
    k = tick / UNIT[unit]

    rows = []
    for item in a.signals.split(','):
        key, _, mode = item.strip().partition(':')
        full = find(names, key)
        vid, width = names[full]
        rows.append((key.split('.')[-1], width, mode, segments(changes.get(vid, []), t0, t1)))

    height = sum(2.4 if m else 1.0 for _, _, m, _ in rows)
    fig, ax = plt.subplots(figsize=(a.width, 0.9 + 0.5 * height))
    y, ticks, labels, ncol = 0.0, [], [], 0
    for name, width, mode, segs in rows:
        h = 2.4 if mode else 1.0
        lo, hi = y - h + 0.18, y - 0.18
        if mode:
            pts = [(s, e, to_int(v, width, mode == 's')) for s, e, v in segs]
            vals = [p[2] for p in pts if p[2] is not None]
            vmin, vmax = (min(vals), max(vals)) if vals else (0, 1)
            rng = (vmax - vmin) or 1
            xs, ys = [], []
            for s, e, v in pts:
                yy = float('nan') if v is None else lo + (v - vmin) / rng * (hi - lo)
                xs += [s * k, e * k]
                ys += [yy, yy]
            col = ANALOG[ncol % len(ANALOG)]
            ncol += 1
            ax.plot(xs, ys, color=col, lw=1.3)
            ax.text(t1 * k, hi, f' {vmax}', va='center', ha='left', fontsize=7, color=col)
            ax.text(t1 * k, lo, f' {vmin}', va='center', ha='left', fontsize=7, color=col)
            ax.axhline(lo - 0.09, color='#dddddd', lw=0.5)
        elif width == 1:
            xs, ys = [], []
            for s, e, v in segs:
                if v in ('0', '1'):
                    yy = hi if v == '1' else lo
                    xs += [s * k, e * k]
                    ys += [yy, yy]
                else:
                    ax.plot([s * k, e * k], [(lo + hi) / 2] * 2, color=BAD, lw=1.2)
                    xs += [float('nan')]
                    ys += [float('nan')]
            ax.plot(xs, ys, color=INK, lw=1.1)
        else:
            dense = len(segs) > 120
            for i, (s, e, v) in enumerate(segs):
                b = bits(v, width)
                unknown = 'x' in b or 'z' in b
                col = BAD if unknown else INK
                if dense:
                    ax.fill_between([s * k, e * k], lo, hi, color=col, alpha=0.25, lw=0)
                    continue
                ax.plot([s * k, e * k], [hi, hi], color=col, lw=1.0)
                ax.plot([s * k, e * k], [lo, lo], color=col, lw=1.0)
                if i:
                    ax.plot([s * k, s * k], [lo, hi], color=INK, lw=0.8)
                txt = 'x' if unknown else format(int(b, 2), 'x').upper()
                # draw the label only if the text fits inside its segment (7 pt font ~ 4.4 pt per char)
                if (e - s) > 0.03 * (t1 - t0) and (e - s) / (t1 - t0) * a.width * 62 > len(txt) * 4.4 + 4:
                    ax.text((s + e) / 2 * k, (lo + hi) / 2, txt, ha='center', va='center', fontsize=7, color=col, clip_on=True)
        ticks.append((lo + hi) / 2)
        labels.append(name if width == 1 else f'{name}[{width - 1}:0]')
        y -= h

    ax.set_xlim(t0 * k, t1 * k)
    ax.set_ylim(y - 0.1, 0.1)
    ax.set_yticks(ticks)
    ax.set_yticklabels(labels, fontsize=8, family='monospace')
    ax.set_xlabel(f'time ({unit})', fontsize=9)
    ax.tick_params(axis='x', labelsize=8)
    ax.tick_params(axis='y', length=0)
    ax.grid(axis='x', color='#e6e6e6', lw=0.6)
    for sp in ('top', 'right', 'left'):
        ax.spines[sp].set_visible(False)
    if a.title:
        ax.set_title(a.title, fontsize=10, loc='left')
    fig.tight_layout()
    fig.savefig(a.out, dpi=150)
    print(f'wrote {a.out} ({len(rows)} signals, {(t1 - t0) * k:g} {unit})')


if __name__ == '__main__':
    main()
