#!/bin/sh
set -eu
root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT HUP INT TERM
iverilog -g2012 -Wall -s tb_risc8 -o "$tmp/risc8.vvp" "$root"/rtl/*.v "$root/tb/tb_risc8.v"
vvp -n "$tmp/risc8.vvp"
iverilog -g2012 -Wall -s tb_random -o "$tmp/random.vvp" "$root"/rtl/*.v "$root/tb/tb_random.v"
python3 "$root/tests/random_programs.py" "$tmp/random.vvp"
