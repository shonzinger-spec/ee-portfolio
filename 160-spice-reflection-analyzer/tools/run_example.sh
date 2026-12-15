#!/bin/sh
set -eu
mkdir -p output
ngspice -b -o output/ngspice.log spice/capacitive_breakout.cir
python3 -m reflection --input output/capacitive_breakout.wrdata --format wrdata --out output/analysis
