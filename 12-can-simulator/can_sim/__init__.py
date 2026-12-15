"""Deterministic classic CAN 2.0B arbitration and telemetry simulator."""
from .engine import CanFrame, Ecu, simulate_bus, encode_frame_bits
__all__=["CanFrame","Ecu","simulate_bus","encode_frame_bits"]
