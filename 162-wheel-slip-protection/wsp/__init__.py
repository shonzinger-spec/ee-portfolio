"""Reduced wheel-rail adhesion and traction slip protection simulation."""

from .model import Config, Surface, adhesion_coefficient, compare, run

__all__ = ["Config", "Surface", "adhesion_coefficient", "compare", "run"]
