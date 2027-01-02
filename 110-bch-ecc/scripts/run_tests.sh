#!/bin/sh
set -eu
root="$(cd "$(dirname "$0")/.." && pwd)"; out="$(mktemp -d)"; trap 'rm -rf "$out"' EXIT
iverilog -g2012 -Wall -s tb_bch15_7_decoder -o "$out/sim" "$root"/rtl/*.v "$root/tb/tb_bch15_7_decoder.v"
vvp -n "$out/sim"
