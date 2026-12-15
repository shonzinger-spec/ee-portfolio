#!/bin/sh
set -eu
root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT HUP INT TERM
iverilog -g2012 -Wall -s tb_aes128_pipeline -o "$tmp/aes.vvp" "$root"/rtl/*.v "$root/tb/tb_aes128_pipeline.v"
vvp "$tmp/aes.vvp"
