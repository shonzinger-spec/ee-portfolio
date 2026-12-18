#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
cc -std=c11 -Wall -Wextra -Werror -pedantic -O2 main.c -o "$tmp/test"
for case_name in Flat Hill; do
    "$tmp/test" "$case_name" > "$tmp/$case_name.csv"
done
python3 - "$tmp" <<'TRACE'
import csv
import json
from pathlib import Path
import sys

trace = {"axis": "Time (s)", "unit": "m", "names": ["Gap", "Stopping envelope"], "parameter": "Scenario", "cases": {}, "source": "main.c"}
for path in sorted(Path(sys.argv[1]).glob('*.csv')):
    with path.open() as stream:
        rows = [list(map(float, row)) for row in csv.reader(stream)
                if row and '$finish called' not in row[0]]
    assert 3 <= len(rows) <= 1500 and all(len(row) == 3 for row in rows)
    assert all(a[0] < b[0] for a, b in zip(rows, rows[1:]))
    trace['cases'][path.stem] = list(zip(*rows))
    print(path.stem, len(rows), 'samples')
assert trace['cases']
Path('trace.json').write_text(json.dumps(trace, allow_nan=False) + '\n')
TRACE
