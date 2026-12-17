#!/bin/sh
# Simulate a Verilog testbench with Icarus Verilog and draw its waveforms.
#
#   tools/hdl_wave.sh <tb_top> <out.png> <signals> [vcd_plot options] -- <sources...>
#
# The testbench is not modified: a small dump module is compiled next to it.
# <signals> and the options are passed to tools/vcd_plot.py (see its --help).
# Needs iverilog, vvp, python3 and matplotlib.
set -eu
[ "$#" -ge 5 ] || { sed -n '2,8p' "$0"; exit 2; }
here=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
top=$1; out=$2; sigs=$3; shift 3
opts=""
while [ "$#" -gt 0 ] && [ "$1" != "--" ]; do
    opts="$opts
$1"; shift
done
[ "$#" -gt 0 ] || { echo "hdl_wave: missing -- before the sources" >&2; exit 2; }
shift
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT HUP INT TERM
cat > "$tmp/wave_dump.v" <<EOF
module wave_dump;
    initial begin
        \$dumpfile("$tmp/wave.vcd");
        \$dumpvars(0, $top);
    end
endmodule
EOF
iverilog -g2012 -s "$top" -s wave_dump -o "$tmp/sim.vvp" "$@" "$tmp/wave_dump.v"
vvp -n "$tmp/sim.vvp" > "$tmp/sim.log" 2>&1 || { cat "$tmp/sim.log"; exit 1; }
tail -n 3 "$tmp/sim.log"
mkdir -p "$(dirname -- "$out")"
old_ifs=$IFS
IFS='
'
# shellcheck disable=SC2086
set -- $opts
IFS=$old_ifs
if [ "${EE_LAB_EXPORT:-}" = 1 ]; then
    exec python3 "$here/lab/digital.py" "$tmp/wave.vcd" -o "$out" -s "$sigs" "$@"
fi
python3 "$here/vcd_plot.py" "$tmp/wave.vcd" -o "$out" -s "$sigs" "$@"
