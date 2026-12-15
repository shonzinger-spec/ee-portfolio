"""Steady-state PCB thermal mesh and via-placement optimizer."""

from .model import Config, Result, optimize, solve, via_conductance_w_k

__all__ = ["Config", "Result", "optimize", "solve", "via_conductance_w_k"]
