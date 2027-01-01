#!/bin/sh
set -eu
root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT HUP INT TERM
for top in tb_cordic16 tb_full_turn; do
    iverilog -g2012 -Wall -s "$top" -o "$tmp/$top.vvp" "$root"/rtl/*.v "$root/tb/$top.v"
    vvp -n "$tmp/$top.vvp"
done
