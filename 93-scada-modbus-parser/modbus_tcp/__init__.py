"""Modbus TCP frame parsing and validation (project 93).

A synthetic SCADA monitoring tool for raw Modbus/TCP traffic:

- ``frames``    MBAP + PDU parsing with per-function-code validation rules,
                exception-frame handling, and machine-readable error codes.
- ``simulator`` deterministic PLC traffic generator: valid request/response
                pairs across the common function codes, plus a seeded
                corruption injector (bad protocol ID, length mismatch, bad
                function code, short frames, illegal values).
- ``monitor``   stream statistics: per-function-code counts, error
                categories, transaction-ID request/response matching.

Everything is simulation: no PLC, network or SCADA server exists here and
nothing is a claim about any real product.
"""

from .frames import (FUNCTION_NAMES, ERROR_NAMES, EXCEPTION_NAMES,
                     ParsedFrame, parse_frame, parse_stream, hex_to_bytes)
from .simulator import TrafficConfig, generate_traffic
from .monitor import MonitorReport, monitor_stream

__version__ = "1.0.0"

__all__ = [
    "FUNCTION_NAMES", "ERROR_NAMES", "EXCEPTION_NAMES", "ParsedFrame",
    "parse_frame", "parse_stream", "hex_to_bytes",
    "TrafficConfig", "generate_traffic",
    "MonitorReport", "monitor_stream",
    "__version__",
]
