#!/bin/sh
set -eu
root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT HUP INT TERM
cp -R "$root/rtl" "$root/tb" "$tmp/"
sed "s/stable_count >= FILTER_TICKS - 1/1'b1/" "$tmp/rtl/sensor_filter.v" > "$tmp/rtl/sensor_filter-mutant.v"
mv "$tmp/rtl/sensor_filter-mutant.v" "$tmp/rtl/sensor_filter.v"
iverilog -g2012 -s tb_axle_counter -o "$tmp/sim.out" "$tmp"/rtl/*.v "$tmp/tb/tb_axle_counter.sv"
if vvp "$tmp/sim.out" > "$tmp/result.log" 2>&1; then
    cat "$tmp/result.log"
    echo "ERROR: filter-bypass mutant survived" >&2
    exit 1
fi
cat "$tmp/result.log"
echo "PASS: input-filter bypass mutant was rejected"
