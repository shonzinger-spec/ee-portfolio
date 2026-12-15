#!/usr/bin/env bash
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)";tmp="$(mktemp -d)";trap 'rm -rf "$tmp"' EXIT
cp -R "$root/nvic_sim" "$root/tests" "$tmp/"
python - "$tmp/nvic_sim/model.py" <<'PY'
from pathlib import Path
import sys
p=Path(sys.argv[1]);s=p.read_text();needle="preempt_priority<config.irqs[active].preempt_priority"
assert needle in s
p.write_text(s.replace(needle,"preempt_priority<=config.irqs[active].preempt_priority",1))
PY
if (cd "$tmp" && PYTHONPATH=. pytest -q tests/test_model.py::test_equal_preemption_group_subpriority_does_not_preempt); then echo 'FAIL: equal-priority preemption mutant escaped';exit 1;else echo 'PASS: equal-priority preemption mutant detected';fi
