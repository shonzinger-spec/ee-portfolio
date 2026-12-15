#!/bin/sh
set -eu
root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT HUP INT TERM
iverilog -g2012 -Wall -s tb_cordic16 -o "$tmp/cordic.vvp" "$root"/rtl/*.v "$root/tb/tb_cordic16.v"
vvp "$tmp/cordic.vvp"
