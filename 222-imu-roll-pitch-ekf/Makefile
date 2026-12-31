PYTHON ?= python3

.PHONY: test demo validate robustness clean

test:
	$(PYTHON) -m pytest

demo:
	$(PYTHON) -m imu_ekf

validate: test demo

robustness:
	$(PYTHON) tools/robustness_sweep.py

clean:
	rm -rf .pytest_cache imu_ekf/__pycache__ tests/__pycache__
	rm -f docs/attitude_trace.csv docs/validation.json docs/attitude_estimate.png docs/measurement_weight.png docs/robustness.csv docs/maneuvers.csv
