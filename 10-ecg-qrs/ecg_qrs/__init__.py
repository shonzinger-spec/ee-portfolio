"""Synthetic ECG generation and causal QRS detection."""

from .detector import DetectorConfig, DetectionResult, detect_qrs
from .synth import EcgRecord, generate_ecg

__all__ = ["DetectorConfig", "DetectionResult", "EcgRecord", "detect_qrs", "generate_ecg"]
