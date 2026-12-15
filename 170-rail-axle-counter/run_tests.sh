#!/bin/sh
set -eu
root=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT HUP INT TERM
iverilog -g2012 -Wall -s tb_axle_counter -o "$tmp/axle_counter_tb" \
  "$root/rtl/sensor_filter.v" "$root/rtl/direction_decoder.v" \
  "$root/rtl/axle_counter_block.v" "$root/tb/tb_axle_counter.sv"
vvp "$tmp/axle_counter_tb"
