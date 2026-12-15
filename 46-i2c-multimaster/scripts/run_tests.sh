#!/bin/sh
set -eu
root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT HUP INT TERM
iverilog -g2012 -Wall -s tb_i2c_master_tx -o "$tmp/i2c.vvp" "$root"/rtl/*.v "$root/tb/tb_i2c_master_tx.v"
vvp "$tmp/i2c.vvp"
