"""Relay-feedback PID autotuner - Astrom-Hagglund method (project 95).

A synthetic study of industrial loop tuning:

- ``process``  FOPDT/SOPDT heating processes simulated exactly in discrete
               time (ZOH first-order lag + pure delay buffer), plus the
               analytic ultimate gain/period for cross-checking.
- ``relay``    the relay feedback test: symmetric relay with hysteresis,
               limit-cycle detection, ultimate gain Ku = 4h/(pi*a) and
               period Pu extraction with the hysteresis phase correction.
- ``pid``      positional PID with anti-windup and derivative filtering.
- ``tuner``    Ziegler-Nichols and Tyreus-Luyben rules from (Ku, Pu), and
               the closed-loop step-test metrics (overshoot, decay ratio,
               settling time).

Everything is simulation: no plant, transmitter or controller hardware
exists here and nothing is a claim about any real product.
"""

from .process import ProcessConfig, FOPDTProcess, SOPDTProcess
from .process import analytic_ultimate, HysteresisRelay
from .relay import RelayTestConfig, run_relay_test, RelayResult
from .pid import PIDConfig, PIDController
from .tuner import tuning_rules, TuningResult, closed_loop_step_test

__version__ = "1.0.0"

__all__ = [
    "ProcessConfig", "FOPDTProcess", "SOPDTProcess",
    "analytic_ultimate", "HysteresisRelay",
    "RelayTestConfig", "run_relay_test", "RelayResult",
    "PIDConfig", "PIDController",
    "tuning_rules", "TuningResult", "closed_loop_step_test",
    "__version__",
]
