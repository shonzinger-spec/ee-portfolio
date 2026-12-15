PYTHON ?= python3
.PHONY: test negative run

test:
	$(PYTHON) -m pytest -q tests

negative:
	./tests/negative_gate.sh

run:
	$(PYTHON) run_coordination.py
