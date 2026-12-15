#!/bin/sh
set -eu
root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
cd "$root"
mkdir -p results
ngspice -b sim/defib_protection.cir > results/ngspice.log 2>&1
if grep -Eq 'Error:|aborted|No. of Data Rows : 0' results/ngspice.log; then
    cat results/ngspice.log
    exit 1
fi
cat results/ngspice.log
