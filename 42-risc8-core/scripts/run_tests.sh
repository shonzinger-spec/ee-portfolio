#!/bin/sh
set -eu
root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT HUP INT TERM
iverilog -g2012 -Wall -s tb_risc8 -o "$tmp/risc8.vvp" "$root"/rtl/*.v "$root/tb/tb_risc8.v"
vvp "$tmp/risc8.vvp"
