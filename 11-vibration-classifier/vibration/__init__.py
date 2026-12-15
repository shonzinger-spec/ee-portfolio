"""Synthetic vibration maintenance benchmark."""
from .engine import classify_window, extract_features
from .synth import make_dataset

__all__ = ["classify_window", "extract_features", "make_dataset"]
