#!/bin/sh
set -eu

source_file="$(dirname "$0")/../dc_power_telemetry.v"
testbench="$(dirname "$0")/../tb_dc_power_telemetry.v"
mutant="/tmp/prompt190-mutant.v"
binary="/tmp/prompt190-mutant.vvp"
log="/tmp/prompt190-mutant.log"

# Deliberately swap adjacent RMS channel addresses. The self-checking testbench
# must fail when it reads monitor 0 phase-A voltage.
sed 's/read_index = (s_axi_araddr - RMS_BASE) >> 2;/read_index = ((s_axi_araddr - RMS_BASE) >> 2) ^ 1;/' "$source_file" > "$mutant"
if ! grep -q 'read_index = ((s_axi_araddr - RMS_BASE) >> 2) \^ 1;' "$mutant"; then
    echo "could not apply the channel-index mutant" >&2
    exit 1
fi

iverilog -g2012 -Wall -s tb_dc_power_telemetry -o "$binary" "$mutant" "$testbench"
if vvp "$binary" >"$log" 2>&1; then
    echo "FAIL: channel-index mutant escaped the testbench" >&2
    cat "$log"
    exit 1
fi
echo "PASS: channel-index mutant rejected"
