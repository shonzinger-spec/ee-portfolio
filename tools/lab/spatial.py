"""Run from repository root after exporting traces. Build public descriptions and geometry."""
import csv
import json
import re
import sys
from pathlib import Path

out = Path('docs')
projects = json.loads((out/'index.json').read_text())
folders = {p['id']: Path(p['folder']) for p in projects}


def samples(key):
    return json.loads((out/'data'/f'{key}.json').read_text())['cases']


def write(name, value):
    (out/name).write_text(json.dumps(value, ensure_ascii=False, separators=(',', ':'))+'\n')


def intro(folder):
    section = (folder/'README.md').read_text().split('## In plain words', 1)[1].strip()
    question, steps, _ = section.split('\n\n', 2)
    lines = steps.splitlines()
    if len(lines) != 3 or any(not line.startswith(f'{i}. ') for i, line in enumerate(lines, 1)):
        raise ValueError(f'Expected three steps in {folder}')
    return '\n\n'.join([question.strip('*'), *(line[3:] for line in lines)])


write('about.json', {k: intro(v) for k, v in folders.items()})
geometry = {}
for key, width, depth in [('01', 75, 50), ('02', 54, 40)]:
    board = next(folders[key].glob('hw/kicad/*.kicad_pcb')).read_text()
    parts = []
    for fp in board.split('\n\t(footprint "')[1:]:
        fp = fp.split('\n\t)')[0]
        ref = re.search(r'property "Reference" "([^"]+)', fp)[1]
        loc = list(map(float, re.search(r'\(at ([^)]*)', fp)[1].split()))
        pads = [list(map(float, (a+' '+s).split())) for a, s in
                re.findall(r'\(pad [^\n]+\s+\(at ([^)]*)\)\s+\(size ([^)]*)', fp)]
        assert pads, ref
        parts.append([ref, *loc[:2], loc[2] if len(loc)>2 else 0, pads])
    traces = re.findall(r'\(segment\s+\(start ([^)]*)\)\s+\(end ([^)]*)\)\s+\(width ([^)]*)\)[^"]*"([FB]).Cu"', board)
    geometry[key] = [width, depth, parts, [list(map(float, (a+' '+b+' '+w).split()))+[side] for a,b,w,side in traces]]
    print(key,len(parts),len(traces))

sys.path.insert(0, str(folders['150']))
from lorenz.model import load_scenario, simulate
trace = simulate(load_scenario(folders['150']/'examples/lorenz.json')[1])['trace']
x, y, z = samples('150')['Reference']
rows = trace[[round(t*1000) for t in x]]
assert max(abs(rows[:,1]-y)) < 1e-4 and max(abs(rows[:,2]-z)) < 1e-4
geometry['150'] = rows[:,3].round(7).tolist()
delta = {}
with (folders['204']/'outputs/delta_torque_profiles.csv').open() as src:
    for row in list(csv.reader(src))[1:]:
        key = row[0].replace('_',' ')
        delta.setdefault(key, []).append([round(float(n),7) for n in row[2:8]])
for key, data in samples('204').items():
    assert len(delta[key]) == len(data[0])
geometry['204'] = delta

for key, file, columns in [('04','docs/charge_log.csv',[2,3,4,5]), ('76','output/power_trace.csv',[2,3])]:
    with (folders[key]/file).open() as src:
        lookup = {round(float(r[0]),5):[float(r[c]) for c in columns] for r in list(csv.reader(src))[1:]}
    geometry[key] = [lookup[round(t,5)] for t in samples(key)['Reference'][0]]

for key in ('164','166'):
    config = json.loads((folders[key]/'examples/demo.json').read_text())
    length = config.get('length_km', config.get('track_length_km'))
    geometry[key] = [[(r.get('initial_km', r.get('initial_position_km')) +
                       max(0,t-r['start_s'])*r['speed_m_s']/1000)/length
                      for r in config['trains']] for t in samples(key)['Reference'][0]]
sys.path.insert(0, str(folders['192']))
from reactor import simulate as transient, ReactorConfig
rod = {round(row['time_s'],5):row['rod_position_pu'] for row in transient(ReactorConfig(), controller_enabled=True)[0]}
geometry['192'] = [rod[round(t,5)] for t in samples('192')['Reference'][0]]

sys.path.insert(0, str(folders['104']))
from cts_htree.model import Buffer, Design, Sink, build_htree
raw = json.loads((folders['104']/'examples/die.json').read_text())
tree = build_htree(Design(raw['width_um'], raw['height_um'], tuple(Sink(**s) for s in raw['sinks']),
                          raw['wire_resistance_ohm_per_um'], raw['wire_capacitance_ff_per_um'],
                          raw['driver_resistance_ohm'], tuple(Buffer(**s) for s in raw['buffers'])))
geometry['104'] = [dict(tree.nodes), list(tree.edges)]
write('geometry.json', geometry)
