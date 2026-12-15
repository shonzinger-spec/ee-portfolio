#!/bin/sh
set -eu
root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT HUP INT TERM
iverilog -g2012 -Wall -s tb_traffic_light_fsm -o "$tmp/traffic.vvp" "$root"/rtl/*.v "$root/tb/tb_traffic_light_fsm.v"
vvp "$tmp/traffic.vvp"
